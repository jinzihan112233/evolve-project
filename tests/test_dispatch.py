"""Offline contract tests. No host, project store or clock is involved."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'evolve-project' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import dispatch


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            'project_id': 'demo', 'schedule': {}, 'run': None,
            'config': {'values': {'schedule.preference': 'auto'}, 'locks': []},
        }
        self.owner = dict(project_id='demo', purpose='maintenance')
        self.spec = dict(cadence='Mondays at 09:00', timezone='Asia/Shanghai',
                         scope='Local checks only', budget='30 minutes total, no spend',
                         stop='Stop when the checks pass', kind='finite')
        self.request = dict(**self.owner, capability='available', intent='enable',
                            authorized=True, spec=self.spec, plans=[])
        self.plan = dict(**self.owner, plan_id='n1', status='enabled',
                         spec={**self.spec, 'session': 'thread'})
        self.wake = dict(**self.owner, plan_id='n1', capability='available', plans=[self.plan],
                         writer_free=True, reconciled=True, budget_ok=True, stop_reached=False)

    def call(self, action, **data):
        before, inputs = deepcopy(self.state), deepcopy(data)
        result = dispatch.evaluate(self.state, action, data)
        self.assertEqual(data, inputs)
        if action in ('inspect', 'wake'):
            self.assertEqual(self.state, before)
        else:
            self.assertEqual(self.state, {**before, 'schedule': self.state['schedule']})
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(json.loads(json.dumps(self.state)), self.state)
        self.assertIs(type(result['execute']), bool)
        self.assertTrue(result['next'])
        if action == 'wake':
            self.assertIs(type(result['allowed']), bool)
        return result

    def confirm(self, operation, outcome='readback', **extra):
        return self.call('confirm', **self.owner, operation_id=operation['operation_id'],
                         outcome=outcome, **extra)

    def enable(self):
        op = self.call('request', **self.request)
        self.assertTrue(op['execute'])
        return self.confirm(op, plans=[self.plan])

    def control(self, intent, **extra):
        data = dict(**self.owner, capability='available', authorized=True,
                    intent=intent, plan_id='n1', plans=[self.plan])
        return self.call('request', **{**data, **extra})

    def test_s01_s03_capability_and_preference_do_not_schedule_anything(self):
        for preference, capability, expected in (
            ('auto', 'available', 'B'), ('A', 'available', 'A'),
            ('B', 'unsupported', 'A'), ('auto', 'unsupported', 'A'),
            ('B', 'unknown', 'unknown'), ('A', 'unknown', 'A'),
        ):
            with self.subTest(preference=preference, capability=capability):
                self.state['config']['values']['schedule.preference'] = preference
                info = self.call('inspect', capability=capability)
                self.assertEqual(info['effective'], expected)
                self.assertEqual(info['preference'], preference)
                self.assertTrue(info['manual'])
                self.assertEqual(info['activation'], 'unconfigured')
                self.assertFalse(info['execute'])
        self.assertEqual(self.state['schedule'], {})

    def test_s02_s03_a_and_unavailable_hosts_cannot_create_even_if_authorized(self):
        for capability in ('unsupported', 'unknown'):
            self.assertFalse(self.call('request', **dict(self.request, capability=capability))['execute'])
        self.state['config'] = {'values': {'schedule.preference': 'A'}, 'locks': ['schedule.preference']}
        self.assertFalse(self.call('request', **self.request)['execute'])
        self.assertEqual(self.call('inspect', capability='available')['effective'], 'A')
        self.assertFalse(self.state['schedule'])

    def test_s01_s09_inspect_distinguishes_cached_intent_from_live_status(self):
        self.state['config'] = {}
        info = self.call('inspect')
        self.assertEqual(info['project_id'], 'demo')
        self.assertEqual(info['effective'], 'unknown')
        self.assertNotIn('values', self.state['config'])
        op = self.call('request', **self.request)
        self.assertEqual(self.call('inspect')['activation'], 'pending')
        observed = self.call('inspect', **self.owner, capability='available', plans=[self.plan])
        self.assertEqual(observed['activation'], 'enabled')
        self.assertFalse(observed['execute'])
        self.assertFalse(self.call('wake', **self.wake)['allowed'])
        self.confirm(op, plans=[self.plan])
        cached = self.call('inspect', capability='available')
        self.assertEqual(cached['activation'], 'unknown')
        cached['records'].clear()
        self.assertTrue(self.call('wake', **self.wake)['allowed'])

    def test_s04_incomplete_or_unauthorized_is_not_an_intent(self):
        for key in self.spec:
            with self.subTest(key=key):
                data = dict(self.request, spec={k: v for k, v in self.spec.items() if k != key})
                info = self.call('request', **data)
                self.assertFalse(info['execute'])
                self.assertEqual(info['missing'], [key])
        for key in ('authorized', 'capability', 'plans'):
            self.assertFalse(self.call('request', **{k: v for k, v in self.request.items() if k != key})['execute'])
        self.assertFalse(self.call('request', **dict(self.request, authorized=False))['execute'])
        self.assertFalse(self.state['schedule'])

    def test_s04_one_durable_intent_before_any_host_step(self):
        initial = deepcopy(self.state)
        first = self.call('request', **self.request)
        self.assertTrue(first['execute'])
        self.assertEqual(first['host_action'], 'create')
        self.assertEqual(first['activation'], 'pending')
        self.assertEqual(first['target'], {k: v for k, v in self.plan.items() if k != 'plan_id'})
        self.assertEqual(dispatch.evaluate(initial, 'request', self.request), first)
        saved = deepcopy(self.state)
        first['target']['spec']['budget'] = 'changed'
        self.spec['scope'] = 'a different request'
        self.state = json.loads(json.dumps(self.state))
        retry = self.call('request', **self.request)
        self.assertFalse(retry['execute'])
        self.assertEqual(retry['operation_id'], first['operation_id'])
        self.assertEqual(self.state, saved)
        self.assertEqual(self.call('inspect')['records']['maintenance']['stage'], 'pending')

    def test_s04_s07_receipt_pins_the_id_but_only_readback_verifies_once(self):
        op = self.call('request', **{**self.request, 'capability': 'suggest_only'})
        self.assertEqual(op['host_action'], 'suggest')
        self.assertEqual(self.confirm(op, 'suggested')['stage'], 'suggested')
        receipt = self.confirm(op, 'configured', plan_id='n1')
        self.assertEqual(receipt['stage'], 'configured')
        self.assertNotEqual(receipt['activation'], 'enabled')
        self.assertFalse(receipt['notify'])
        self.assertFalse(self.call('request', **self.request)['execute'])
        other = dict(self.plan, plan_id='n2')
        self.assertEqual(self.confirm(op, plans=[other])['decision'], 'conflict')
        self.assertEqual(self.confirm(op, plans=[other, self.plan])['decision'], 'conflict')
        verified = self.confirm(op, plans=[self.plan])
        self.assertTrue(verified['notify'])
        self.assertEqual(verified['activation'], 'enabled')
        self.assertEqual(verified['stage'], 'verified')
        self.assertFalse(verified['execute'])
        saved = deepcopy(self.state)
        self.assertFalse(self.confirm(op, plans=[self.plan])['notify'])
        self.assertFalse(self.confirm(op, 'configured', plan_id='n1')['notify'])
        repeat = self.call('request', **dict(self.request, plans=[self.plan]))
        self.assertEqual(repeat['decision'], 'reuse')
        self.assertFalse(repeat['execute'])
        self.assertEqual(self.state, saved)

    def test_s05_s06_s11_s12_wake_only_checks_entry_to_the_shared_start(self):
        self.assertFalse(self.call('wake', **self.wake)['allowed'])
        self.enable()
        for status in ('running', 'paused', 'blocked', 'stopped', 'idle', 'done'):
            self.state['run'] = dict(id='last', status=status, remaining=2, charged=['r1'])
            result = self.call('wake', **self.wake)
            self.assertEqual(result['allowed'], status in ('idle', 'done'))
            self.assertFalse(result['execute'])
        for key in ('budget_ok', 'reconciled', 'writer_free', 'stop_reached'):
            with self.subTest(key=key):
                data = dict(self.wake)
                del data[key]
                self.assertFalse(self.call('wake', **data)['allowed'])
                data[key] = not self.wake[key]
                self.assertFalse(self.call('wake', **data)['allowed'])
        self.assertTrue(self.call('wake', **self.wake)['allowed'])

    def test_s07_crash_without_receipt_reconciles_but_never_replays_create(self):
        op = self.call('request', **self.request)
        unknown = self.confirm(op, 'unknown')
        self.assertEqual(unknown['activation'], 'unknown')
        for _ in range(10):
            self.state = json.loads(json.dumps(self.state))
            self.assertFalse(self.call('request', **self.request)['execute'])
            self.assertFalse(self.call('wake', **self.wake)['allowed'])
        for plans in (None, [], [dict(self.plan, status='paused')],
                      [dict(self.plan, purpose='other')], [dict(self.plan, project_id='foreign')]):
            self.assertEqual(self.confirm(op, plans=plans)['activation'], 'unknown')
        for field, value in dict(cadence='Fridays', timezone='UTC', scope='Elsewhere',
                                 budget='Unlimited', stop='Never', session='standalone', kind='watch').items():
            altered = dict(self.plan, spec={**self.plan['spec'], field: value})
            self.assertEqual(self.confirm(op, plans=[altered])['decision'], 'mismatch')
            self.assertFalse(self.call('wake', **self.wake)['allowed'])
        self.assertEqual(self.confirm(op, plans=[self.plan])['activation'], 'enabled')
        self.assertTrue(self.call('wake', **self.wake)['allowed'])

    def test_s04_existing_plan_reused_then_updated_only_by_id(self):
        data = dict(self.request, plans=[self.plan])
        adopted = self.call('request', **data)
        self.assertFalse(adopted['execute'])
        self.assertEqual(adopted['activation'], 'enabled')
        data['spec'] = dict(self.spec, session='standalone', cadence='Fridays at 15:00')
        self.assertEqual(self.call('request', **data)['decision'], 'id_required')
        update = self.call('request', **dict(data, plan_id='n1'))
        self.assertEqual(update['host_action'], 'update')
        self.assertNotEqual(adopted['operation_id'], update['operation_id'])
        self.assertFalse(self.call('wake', **self.wake)['allowed'])
        with self.assertRaises(ValueError):
            self.confirm(adopted, plans=[self.plan])
        with self.assertRaises(ValueError):
            self.confirm(update, 'configured', plan_id='n2')
        revised = dict(self.plan, spec=data['spec'])
        self.assertEqual(self.confirm(update, plans=[revised])['activation'], 'enabled')
        replay = self.call('request', **dict(data, plan_id='n1'))
        self.assertFalse(replay['execute'], 'an old pre-update snapshot must not replay the update')
        self.assertFalse(self.call('wake', **self.wake)['allowed'])
        self.assertTrue(self.call('wake', **dict(self.wake, plans=[revised]))['allowed'])

    def test_s08_switch_to_a_is_not_a_shutdown_or_permission(self):
        self.enable()
        self.state['config']['values']['schedule.preference'] = 'A'
        self.assertFalse(self.call('wake', **self.wake)['allowed'])
        self.assertFalse(self.control('disable', authorized=False)['execute'])
        self.assertFalse(self.control('disable', plan_id='n2')['execute'])
        foreign = dict(self.plan, project_id='other', plan_id='n2')
        op = self.control('disable', plans=[foreign, self.plan])
        self.assertEqual(op['host_action'], 'disable')
        self.assertEqual(op['target'], dict(self.plan, status='disabled'))
        self.assertNotEqual(op['activation'], 'disabled')
        self.assertFalse(self.control('disable')['execute'])
        for plans in ([foreign], [self.plan], [], None):
            self.assertEqual(self.confirm(op, plans=plans)['activation'], 'unknown')
        off = dict(self.plan, status='disabled')
        verified = self.confirm(op, plans=[foreign, off])
        self.assertEqual(verified['activation'], 'disabled')
        self.assertTrue(verified['manual'])
        self.assertFalse(self.control('disable')['execute'], 'stale pre-disable snapshot')
        self.state['config']['values']['schedule.preference'] = 'auto'
        self.assertFalse(self.call('wake', **dict(self.wake, plans=[off]))['allowed'])
        self.assertFalse(self.control('disable', plans=[off])['execute'])

    def test_s09_cannot_replace_unreadable_missing_ambiguous_or_reassigned_plan(self):
        self.enable()
        saved = deepcopy(self.state)
        for changes in (dict(capability='unknown'), dict(capability='unsupported'),
                        dict(plans=None), dict(plans=[]), dict(plans=[dict(self.plan, plan_id='n2')]),
                        dict(plans=[self.plan, self.plan]), dict(plans=[dict(self.plan, project_id='else')]),
                        dict(plans=[self.plan, dict(self.plan, plan_id='n2')])):
            with self.subTest(changes=changes):
                self.assertFalse(self.call('request', **{**self.request, **changes})['execute'])
                self.assertFalse(self.call('wake', **{**self.wake, **changes})['allowed'])
        self.assertEqual(self.call('inspect')['activation'], 'unknown')
        self.assertEqual(self.state, saved)

    def test_s10_finite_end_requires_verified_disable(self):
        self.enable()
        end = self.call('wake', **dict(self.wake, stop_reached=True))
        self.assertFalse(end['allowed'])
        self.assertEqual(end['decision'], 'disable_required')
        self.assertEqual(end['activation'], 'enabled')
        op = self.control('disable')
        off = dict(self.plan, status='disabled')
        self.assertEqual(self.confirm(op, plans=[off])['activation'], 'disabled')

    def test_s10_watch_waits_for_evidence_without_changing_the_cadence(self):
        for spec in (self.spec, self.plan['spec']):
            spec.update(kind='watch', stop='Until cancelled')
        self.enable()
        self.state['run'] = {'status': 'done', 'id': 'previous'}
        self.assertEqual(self.call('wake', **self.wake)['decision'], 'wait')
        self.assertFalse(self.call('wake', **dict(self.wake, new_signal=False))['allowed'])
        self.assertTrue(self.call('wake', **dict(self.wake, new_signal=True))['allowed'])

    def test_s11_pause_and_reenable_keep_the_same_id_and_reject_stale_confirmations(self):
        self.enable()
        op = self.control('pause')
        paused = dict(self.plan, status='paused')
        self.assertEqual(self.confirm(op, plans=[paused])['activation'], 'paused')
        self.assertFalse(self.control('pause')['execute'], 'stale pre-pause snapshot')
        self.assertFalse(self.call('wake', **dict(self.wake, plans=[paused]))['allowed'])
        resumed = self.call('request', **dict(self.request, plans=[paused], plan_id='n1'))
        self.assertEqual(resumed['host_action'], 'update')
        self.confirm(resumed, plans=[self.plan])
        second = self.control('pause')
        self.assertNotEqual(second['operation_id'], op['operation_id'])
        with self.assertRaises(ValueError):
            self.confirm(op, plans=[paused])

    def test_s04_s08_identity_is_project_purpose_and_host_id_not_display_name(self):
        self.enable()
        for key in ('project_id', 'purpose', 'plan_id'):
            bad = {**self.wake, key: 'different'}
            self.assertFalse(self.call('wake', **bad)['allowed'])
        duplicate = dict(self.plan, purpose='other')
        data = dict(self.request, purpose='other', plans=[duplicate])
        self.assertEqual(self.call('request', **data)['decision'], 'conflict')
        other = dict(duplicate, plan_id='n2')
        data['plans'] = [self.plan, other]
        self.assertEqual(self.call('request', **data)['decision'], 'reuse')
        before = deepcopy(self.state['schedule']['other'])
        self.assertFalse(self.control('disable', plans=[other])['execute'])
        self.control('disable', plans=data['plans'])
        self.assertEqual(self.state['schedule']['other'], before)
        self.assertTrue(self.call('wake', **dict(self.wake, purpose='other', plan_id='n2', plans=[other]))['allowed'])

    def test_bad_inputs_raise_value_error_without_mutation(self):
        self.enable()
        bad_cases = [
            ('other', {}), ('inspect', []), ('inspect', {'unexpected': True}),
            ('inspect', {'capability': 'maybe'}), ('inspect', {'capability': []}),
            ('request', dict(self.request, project_id='foreign')),
            ('request', dict(self.request, authorized='true')),
            ('request', dict(self.request, intent='delete')),
            ('request', dict(self.request, intent='pause')),
            ('request', dict(self.request, plans={})),
            ('request', dict(self.request, spec=dict(self.spec, timezone='local'))),
            ('request', dict(self.request, spec=dict(self.spec, cadence=' '))),
            ('request', dict(self.request, spec=dict(self.spec, extra='oops'))),
            ('wake', dict(self.wake, writer_free=1)), ('wake', dict(self.wake, budget_ok='no')),
            ('wake', dict(self.wake, plans=[dict(self.plan, status=True)])),
            ('wake', dict(self.wake, plans=[dict(self.plan, spec=self.spec)])),
            ('wake', dict(self.wake, plans=[dict(self.plan, unknown='x')])),
            ('confirm', dict(self.owner, operation_id='x', outcome='readback', plans=[])),
        ]
        for action, data in bad_cases:
            with self.subTest(action=action, data=data):
                before = deepcopy(self.state)
                with self.assertRaises(ValueError):
                    dispatch.evaluate(self.state, action, data)
                self.assertEqual(self.state, before)
        for changes in (dict(project_id='copied'), dict(schedule={'maintenance': {}}),
                        dict(config={'values': {'schedule.preference': 'C'}}),
                        dict(run={'id': 'stale', 'status': 'unrecognized'})):
            with self.assertRaises(ValueError):
                dispatch.evaluate({**self.state, **changes}, 'wake', self.wake)


    def test_real_deletion_needs_both_a_matching_receipt_and_full_absence(self):
        self.enable()
        op=self.control('disable')
        params=dict(**self.owner,operation_id=op['operation_id'],outcome='deleted',
                    plan_id='n1',plans=[],delete_status='deleted',capability='available')
        saved=deepcopy(self.state)
        for changes in (dict(plan_id='foreign'),dict(plans=None),dict(plans=[self.plan]),
                        dict(delete_status='unknown'),dict(capability='unknown')):
            with self.subTest(changes=changes):
                result=self.call('confirm',**{**params,**changes})
                self.assertNotEqual(result.get('activation'),'disabled')
                self.assertEqual(self.state,saved)
        confirmed=self.call('confirm',**params)
        self.assertEqual(confirmed['activation'],'disabled')
        self.assertTrue(confirmed['notify'])
        self.assertFalse(self.call('confirm',**params)['notify'])
        self.assertFalse(self.call('wake',**self.wake)['allowed'])
        self.assertFalse(self.control('disable',plans=[])['execute'])
        self.assertFalse(self.call('request',**self.request)['execute'])
        self.assertEqual(self.call('request',**dict(self.request,renew=True))['host_action'],'create')

    def test_delete_cannot_replace_disable_authorization(self):
        op=self.call('request',**self.request)
        params=dict(**self.owner,operation_id=op['operation_id'],outcome='deleted',
                    plan_id='n1',plans=[],delete_status='deleted',capability='available')
        with self.assertRaises(ValueError):
            self.call('confirm',**params)

    def test_proposed_reschedule_cannot_prevent_stopping_verified_original(self):
        self.enable()
        changed = dict(self.plan['spec'], cadence='Friday')
        update = self.control('enable',spec=changed,capability='suggest_only')
        self.confirm(update,'suggested')
        self.assertEqual(self.confirm(update,plans=[self.plan])['decision'],'mismatch')
        self.state['config']['values']['schedule.preference']='A'
        for invalid in [dict(authorized=False),dict(plan_id='another'),dict(plans=[]),dict(plans=None)]:
            self.assertFalse(self.control('disable',**invalid)['execute'])
        stopped=self.control('disable')
        self.assertTrue(stopped['execute'])
        self.assertEqual(stopped['target'],dict(self.plan,status='disabled'))
        self.assertFalse(self.control('disable')['execute'])
        with self.assertRaises(ValueError):
            self.confirm(update,plans=[self.plan])
        self.assertEqual(self.confirm(stopped,plans=[stopped['target']])['activation'],'disabled')

if __name__ == '__main__':
    unittest.main()
