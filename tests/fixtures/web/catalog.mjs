export function readCatalog(data) {
  const keys = ['id', 'zone', 'name', 'kind', 'note'];
  const valid = row => keys.every(key => typeof row?.[key] === 'string' && row[key].trim());
  if (!Array.isArray(data) || !data.every(valid) || new Set(data.map(row => row.id)).size !== data.length) {
    throw new Error('无法识别的市集目录');
  }
  return data;
}

export function search(stalls, keyword, zone) {
  const term = keyword.toLowerCase().trim();
  return stalls.filter(row => (!zone || row.zone === zone) &&
    [row.name, row.kind].some(text => text.toLowerCase().includes(term)));
}
