// Use the same authenticated, server-generated workbook download for all MID grids.
export async function downloadReportExcel(
  fetcher: typeof fetch, endpoint: string, params: string,
  groups: readonly (readonly string[])[], filename: string,
) {
  const response = await fetcher(endpoint + '?' + params, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({groups}),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw Error(typeof body?.detail === 'string' ? body.detail : 'Unable to export report (HTTP ' + response.status + ').');
  }
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
