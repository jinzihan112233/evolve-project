"""Deterministic native scheduling decisions. The caller owns storage and I/O."""

from copy import deepcopy
from hashlib import sha256
import json
import re


_SPEC = ('cadence', 'timezone', 'scope', 'budget', 'stop', 'kind', 'session')
_PLAN = {'project_id', 'purpose', 'plan_id', 'spec', 'status'}
_STATUS = {'create': 'enabled', 'update': 'enabled', 'pause': 'paused', 'disable': 'disabled'}
_COMMON = {'capability', 'project_id', 'purpose', 'plans', 'plan_id'}
_CHECKS = {'writer_free', 'reconciled', 'budget_ok', 'stop_reached', 'new_signal'}
_FIELDS = {
    'inspect': _COMMON,
    'request': _COMMON | {'intent', 'authorized', 'spec', 'renew'},
    'confirm': _COMMON | {'operation_id', 'outcome', 'delete_status'},
    'wake': _COMMON | _CHECKS,
}


def _object(value, name, keys=None):
    if not isinstance(value, dict):
        raise ValueError(f'{name} must be an object')
    if keys is not None:
        for key in value:
            if key not in keys:
                raise ValueError(f'unknown {name} field: {key}')
    return value


def _text(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} requires nonempty, trimmed text')
    return value


def _choice(value, name, choices):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f'{name} must be one of: {", ".join(choices)}')
    return value


def _spec(spec, *, partial=False):
    _object(spec, 'spec', _SPEC)
    for key, value in spec.items():
        _text(value, key)
    if 'kind' in spec:
        _choice(spec['kind'], 'kind', ('finite', 'watch'))
    if 'session' in spec:
        _choice(spec['session'], 'session', ('thread', 'standalone'))
    # Check shape only. The host must recognize the zone and support the cadence.
    if 'timezone' in spec and not re.fullmatch(r'UTC|[A-Za-z]+(?:/[A-Za-z0-9_+-]+)+', spec['timezone']):
        raise ValueError('timezone must be UTC or an Area/Location name')
    if not partial and len(spec) != len(_SPEC):
        raise ValueError('incomplete plan spec')


def _plan(plan, *, require_id=True):
    _object(plan, 'plan', _PLAN)
    _text(plan.get('project_id'), 'project_id')
    _text(plan.get('purpose'), 'purpose')
    if require_id or 'plan_id' in plan:
        _text(plan.get('plan_id'), 'plan_id')
    _choice(plan.get('status'), 'status', ('enabled', 'paused', 'disabled'))
    _spec(plan.get('spec'))


def _validate_records(records, project):
    ids = set()
    for purpose, record in records.items():
        _object(record, 'record', {'target', 'operation_id', 'stage', 'change', 'removed'})
        _text(record.get('operation_id'), 'operation_id')
        change = _choice(record.get('change'), 'change', (*_STATUS, 'reuse'))
        stage = _choice(record.get('stage'), 'stage',
                        ('pending', 'suggested', 'configured', 'unknown', 'verified'))
        target = record.get('target')
        _plan(target, require_id=change != 'create' or stage in ('configured', 'verified'))
        if (change == 'reuse' and stage != 'verified') or (change in _STATUS and target['status'] != _STATUS[change]):
            raise ValueError('inconsistent schedule change and target')
        if 'removed' in record and (record['removed'] is not True or stage != 'verified' or change != 'disable'):
            raise ValueError('invalid removal receipt')
        if target['project_id'] != project or target['purpose'] != purpose:
            raise ValueError('schedule owner does not match this project and purpose')
        if 'plan_id' in target:
            if target['plan_id'] in ids:
                raise ValueError('plan bound to multiple purposes')
            ids.add(target['plan_id'])


def _reply(decision, instruction, **details):
    return dict(decision=decision, next=instruction, **details)


def _cached(records):
    if not records:
        return 'unconfigured'
    if all(r['stage'] in ('pending', 'suggested', 'configured') for r in records):
        return 'pending'
    return 'unknown'  # Even a verified record is not a live host observation.


def _summary(records, mode, cap):
    if records:
        return 'Check the original host plans and writer ownership. Changing preference does not stop a plan.'
    if cap == 'unsupported':
        return 'The host cannot schedule another run. Resume manually instead.'
    if mode == 'A':
        return 'Continue manually. Do not schedule new wakes.'
    if mode == 'unknown':
        return 'Check host access. Do not assume another run will start.'
    if cap == 'suggest_only':
        return 'The host requires confirmation. A suggestion does not enable a plan.'
    return 'Native scheduling is available. Run once unless recurrence was explicitly requested.'


def _lookup(records, data):
    """Return the unique owned plan or a refusal. Only a verified empty set permits creation."""
    plans = data.get('plans')
    if plans is None:
        return None, _reply('readback_required', 'Read the complete host list before acting.',
                            activation='unknown')
    purpose = data['purpose']
    known = records.get(purpose, {}).get('target', {}).get('plan_id')
    pinned = data.get('plan_id', known)
    matches = [p for p in plans if p['project_id'] == data['project_id'] and p['purpose'] == purpose]
    ids = {p['plan_id'] for p in plans}
    other_ids = {r['target'].get('plan_id') for key, r in records.items() if key != purpose}
    if (len(ids) != len(plans) or len(matches) > 1 or (known and known != pinned)
            or (pinned and (not matches or matches[0]['plan_id'] != pinned))
            or (matches and matches[0]['plan_id'] in other_ids)):
        return None, _reply('conflict', 'Reconcile the project, purpose and host ID. Do not replace a plan.',
                            activation='unknown')
    return (matches[0] if matches else None), None


def _request(records, data, mode, cap):
    intent = _choice(data.get('intent'), 'intent', ('enable', 'pause', 'disable'))
    if intent == 'enable':
        spec = data.get('spec', {})
        _spec(spec, partial=True)
        spec = {'session': 'thread', **spec}
    elif 'spec' in data:
        raise ValueError('pause and disable must not change the plan spec')

    purpose = data['purpose']
    prior = records.get(purpose)
    # An explicitly requested stop of a freshly verified, pinned plan can
    # supersede a proposed edit. Never infer that an unknown write failed.
    supersede = (prior and prior['stage']=='suggested' and prior['change']=='update'
                 and intent in ('pause','disable') and data.get('plan_id')
                 and data['plan_id']==prior['target'].get('plan_id'))
    if prior and prior['stage'] != 'verified' and not supersede:
        return _reply('pending', 'Reconcile this operation with confirm; never replay it.',
                      **deepcopy(prior))
    if intent == 'enable' and mode == 'A':
        return _reply('manual', 'Continue manually. Check any prior plan separately before claiming it stopped.')
    if cap not in ('available', 'suggest_only'):
        return _reply('unavailable', 'Check host access and existing plans; do not create a replacement.')
    if not data.get('authorized'):
        return _reply('authorization_required', 'Obtain permission for this exact recurring change first.')
    if intent == 'enable':
        missing = [key for key in _SPEC if key not in spec]
        if missing:
            return _reply('incomplete', 'Ask only for the missing decisions; do not guess.', missing=missing)

    if prior and prior.get('removed'):
        # Some hosts remove a completed plan instead of keeping a disabled row.
        # Do not turn a repeat of the original request into a fresh schedule.
        if intent != 'enable' or not data.get('renew') or 'plan_id' in data:
            return _reply('removed', 'Already deleted. A new mandate must explicitly request renewal.')
        if data.get('plans') is None or any(
            item['plan_id'] == prior['target']['plan_id'] or
            (item['project_id']==data['project_id'] and item['purpose']==purpose)
            for item in data['plans']):
            return _reply('conflict','Read back the host and reconcile any existing assignment first.')
        current=None
    else:
        current, refusal = _lookup(records, data)
        if refusal:
            return refusal
    if intent == 'enable':
        target = dict(project_id=data['project_id'], purpose=purpose, spec=spec, status='enabled')
        change = 'create' if current is None else 'update'
        if current:
            target['plan_id'] = current['plan_id']
    else:
        if not current:
            return _reply('not_found', 'Verify the original host ID; absence is not proof of shutdown.',
                          activation='unknown')
        status = 'disabled' if intent == 'disable' or current['status'] == 'disabled' else 'paused'
        target = dict(current, status=status)
        change = intent

    if current == target:
        if prior and prior['target'] == current:
            return _reply('reuse', 'Already verified; do not repeat the change.',
                          activation=current['status'], **deepcopy(prior))
        change = 'reuse'
    elif prior and prior['target'] == target:
        return _reply('conflict', 'The host differs from the last verified result. Reconcile; do not replay it.',
                      activation='unknown')
    elif current and 'plan_id' not in data:
        return _reply('id_required', 'Verify the exact plan ID and authorization before changing it.')

    # Link each new intent to the previous one, even across enable/disable/enable cycles.
    previous = prior['operation_id'] if prior else None
    key = json.dumps([previous, change, target], sort_keys=True).encode('ascii')
    record = dict(operation_id=sha256(key).hexdigest(), target=deepcopy(target), change=change,
                  stage='verified' if change == 'reuse' else 'pending')
    records[purpose] = record
    if change == 'reuse':
        return _reply('reuse', 'Keep the matching host plan; no change needed.',
                      activation=target['status'], **deepcopy(record))
    step = 'suggest' if cap == 'suggest_only' else change
    return _reply('prepare', f'Persist first. Ask the host to {step} only this target once, then read it back.',
                  execute=True, host_action=step, activation='pending', **deepcopy(record))


def _readback(records, data):
    current, refusal = _lookup(records, data)
    if refusal:
        return None, refusal
    target = records[data['purpose']]['target']
    if not current or any(current[key] != value for key, value in target.items()):
        return None, _reply('mismatch', 'Verify all plan details and status on the host. Do not retry.',
                            activation='unknown')
    return current, None


def _confirm(records, data):
    purpose = data['purpose']
    prior = records.get(purpose)
    operation = _text(data.get('operation_id'), 'operation_id')
    if not prior or prior['operation_id'] != operation:
        raise ValueError('unknown or stale operation_id')
    outcome = _choice(data.get('outcome'), 'outcome', ('suggested', 'configured', 'unknown', 'readback', 'deleted'))
    if outcome == 'deleted':
        if prior['change'] != 'disable':
            raise ValueError('deletion requires an outstanding disable decision')
        pinned = prior['target']['plan_id']
        if (data.get('plan_id') != pinned or data.get('delete_status') != 'deleted'
                or data.get('capability') != 'available' or data.get('plans') is None
                or any(plan['plan_id']==pinned or (plan['project_id']==data['project_id']
                       and plan['purpose']==purpose) for plan in data['plans'])):
            return _reply('readback_required', 'Check both the deletion receipt and fresh absence.',
                          activation='unknown')
        record = dict(prior,stage='verified',removed=True)
        records[purpose]=record
        return _reply('verified','Host deletion and absence verified; do not repeat.',
                      activation='disabled',notify=not prior.get('removed'),**deepcopy(record))
    if 'delete_status' in data:
        raise ValueError('delete_status applies only to a deletion receipt')
    if outcome == 'readback':
        current, refusal = _readback(records, data)
        if refusal:
            return refusal
        record = dict(prior, stage='verified', target=deepcopy(current))
        records[purpose] = record
        return _reply('verified', 'Report the observed plan status only, not an actual run.',
                      activation=current['status'], notify=prior['stage'] != 'verified', **deepcopy(record))

    if 'plans' in data or ('plan_id' in data) != (outcome == 'configured'):
        raise ValueError('use plans for readback; a configured receipt requires only plan_id')
    target = prior['target']
    if outcome == 'configured':
        pinned = data['plan_id']
        if (target.get('plan_id', pinned) != pinned or any(
                key != purpose and other['target'].get('plan_id') == pinned
                for key, other in records.items())):
            raise ValueError('receipt does not match the owned plan ID')
        target = dict(target, plan_id=pinned)
    # A late receipt cannot undo stronger evidence or authorize another host step.
    if prior['stage'] == 'verified' or (outcome == 'suggested' and prior['stage'] != 'pending'):
        record = prior
    else:
        record = dict(prior, stage=outcome, target=target)
        records[purpose] = record
    return _reply('readback_required', 'Check the host for this exact plan. Do not issue the change again.',
                  activation=_cached([record]), **deepcopy(record))


def _wake(records, data, mode, run):
    _text(data.get('plan_id'), 'plan_id')
    if run is not None:
        _object(run, 'run')
        _text(run.get('id'), 'run.id')
        status = _choice(run.get('status'), 'run.status',
                         ('running', 'paused', 'blocked', 'done', 'stopped', 'idle'))
        if status not in ('idle', 'done'):
            return _reply(status, 'Skip this wake. Do not take over, resume or charge another round.')
    if mode != 'B':
        return _reply('manual', 'Do not start automatically. Check the preference and host access.')
    record = records.get(data['purpose'])
    if not record or record['stage'] != 'verified':
        return _reply('unverified', 'Reconcile the plan before accepting any wake.')
    current, refusal = _readback(records, data)
    if refusal:
        return refusal
    if current['status'] != 'enabled':
        return _reply('inactive', 'Ignore the wake; this plan is not enabled.', activation=current['status'])
    if not data.get('writer_free'):
        return _reply('busy', 'Skip the wake unless exclusive access can be established.', activation='enabled')
    if not data.get('reconciled'):
        return _reply('reconcile', 'Check user changes, checkpoints and outstanding effects first.',
                      activation='enabled')
    if data.get('stop_reached'):
        return _reply('disable_required', 'Request authorized disable and verify it; do not start.',
                      activation='enabled')
    if 'stop_reached' not in data or not data.get('budget_ok'):
        return _reply('limits', 'Check the original stop rule and remaining budget. Do not renew it.',
                      activation='enabled')
    if current['spec']['kind'] == 'watch' and not data.get('new_signal'):
        return _reply('wait', 'Wait for a new signal at the existing cadence.', activation='enabled')
    return _reply('start', 'Use normal start. Recheck ownership and remaining limits under the project lock.',
                  activation='enabled', allowed=True)


def _mode(preference, capability):
    if preference == 'A' or capability == 'unsupported':
        return 'A'
    return 'unknown' if capability == 'unknown' else 'B'


def evaluate(state: dict, action: str, payload: dict) -> dict:
    """Evaluate one JSON request. Only request and confirm may change schedule."""
    _object(state, 'state')
    project = _text(state.get('project_id'), 'project_id')
    records = _object(state.get('schedule'), 'schedule')
    _validate_records(records, project)
    config = _object(state.get('config'), 'config')
    values = _object(config.get('values', {}), 'config.values')
    pref = _choice(values.get('schedule.preference', 'auto'), 'preference', ('auto', 'A', 'B'))
    _choice(action, 'action', _FIELDS)
    _object(payload, 'payload', _FIELDS[action])
    cap = _choice(payload.get('capability', 'unknown'), 'capability',
                  ('available', 'suggest_only', 'unsupported', 'unknown'))
    mode = _mode(pref, cap)
    base = dict(project_id=project, preference=pref, effective=mode, capability=cap,
                manual=True, execute=False, notify=False)
    if action == 'inspect' and payload.keys() <= {'capability'}:
        return dict(base, decision='inspect', next=_summary(records, mode, cap),
                    activation=_cached(records.values()), records=deepcopy(records))

    _text(payload.get('project_id'), 'project_id')
    purpose = _text(payload.get('purpose'), 'purpose')
    base['activation'] = _cached([records[purpose]] if purpose in records else [])
    if 'plan_id' in payload:
        _text(payload['plan_id'], 'plan_id')
    for key in payload:
        if (key in _CHECKS or key in ('authorized','renew')) and type(payload[key]) is not bool:
            raise ValueError(f'{key} must be a boolean')
    if payload.get('plans') is not None:
        if not isinstance(payload['plans'], list):
            raise ValueError('plans must be a list or null')
        for plan in payload['plans']:
            _plan(plan)
    if action == 'wake':
        if 'run' not in state:
            raise ValueError('missing run state')
        if payload['project_id'] != project:
            return dict(base, allowed=False, decision='conflict', next='Reject a wake for another project.')
        return {**base, 'allowed': False, **_wake(records, payload, mode, state['run'])}
    if payload['project_id'] != project:
        raise ValueError('wrong project_id')
    if action == 'inspect':
        current, refusal = _lookup(records, payload)
        if refusal:
            return {**base, **refusal}
        return dict(base, decision='observed', current=deepcopy(current),
                    activation=current['status'] if current else base['activation'],
                    next='Compare the observation with the intent. Only confirm can close a pending change.')
    if action == 'confirm':
        return {**base, **_confirm(records, payload)}
    return {**base, **_request(records, payload, mode, cap)}
