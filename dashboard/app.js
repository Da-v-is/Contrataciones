const root = location.origin + location.pathname.replace(/\/[^/]*$/, '/');

function parseCSV(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    const next = text[i + 1];

    if (ch === '"') {
      if (inQuotes && next === '"') {
        field += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === ',' && !inQuotes) {
      row.push(field);
      field = '';
    } else if ((ch === '\n' || ch === '\r') && !inQuotes) {
      if (ch === '\r' && next === '\n') i += 1;
      if (field.length || row.length) {
        row.push(field);
        rows.push(row);
        row = [];
        field = '';
      }
    } else {
      field += ch;
    }
  }

  if (field.length || row.length) {
    row.push(field);
    rows.push(row);
  }

  const headers = rows[0] || [];
  return rows.slice(1).map((r) => Object.fromEntries(headers.map((h, idx) => [h, r[idx] ?? ''])));
}

async function fetchText(url) {
  const response = await fetch(url, { cache: 'no-store' });
  if (!response.ok) throw new Error('No se pudo cargar ' + url);
  return response.text();
}

function formatCurrency(value) {
  return 'S/ ' + Number(value || 0).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatPercent(value) {
  return `${(Number(value || 0) * 100).toFixed(2)}%`;
}

function renderMetrics(summary, anomalySummary, totalRows) {
  const metrics = [
    { label: 'Registros analizados', value: totalRows.toLocaleString('es-PE'), note: 'Total de adjudicaciones' },
    { label: 'Monto total adjudicado', value: formatCurrency(summary.total_monto || 0), note: 'Suma de todos los montos' },
    { label: 'Monto promedio', value: formatCurrency(summary.avg_monto || 0), note: 'Promedio por adjudicación' },
    { label: 'Proveedores únicos', value: summary.total_proveedores || 0, note: 'Entidades proveedoras' },
    { label: 'Outliers detectados', value: anomalySummary.length || 0, note: 'Valores atípicos en montos' },
    { label: 'Calidad de datos', value: `${summary.calidad_pct || 100}%`, note: 'Registros completos' },
  ];

  document.getElementById('metrics').innerHTML = metrics.map(item => `
    <article class="card">
      <div class="label">${item.label}</div>
      <div class="metric">${item.value}</div>
      <div class="small muted">${item.note}</div>
    </article>
  `).join('');
}

function renderTopProveedores(rows) {
  const top = rows.slice(0, 15);
  const max = Math.max(...top.map(r => Number(r.monto_total || r.total_award_amount || 0)), 1);
  document.getElementById('categoryBars').innerHTML = top.map((row) => `
    <div class="bar-row">
      <div class="bar-label"><strong>${row.proveedor || row.supplier_name || 'Sin nombre'}</strong><span>${formatCurrency(row.monto_total || row.total_award_amount || 0)}</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${(Number(row.monto_total || row.total_award_amount || 0) / max) * 100}%"></div></div>
    </div>
  `).join('');
}

function renderAnomalies(rows) {
  const list = rows.slice(0, 6);
  document.getElementById('anomalyList').innerHTML = list.length
    ? list.map(r => `<div class="card" style="padding:12px; margin-bottom:8px; background:rgba(17,24,39,.92);">
        <strong>${r.proveedor || r.supplier_name || 'Proveedor'}</strong> · ${r.entidad || r.buyer_name || 'Entidad'}<br>
        <span class="small muted">Monto: ${formatCurrency(r.monto || r.award_amount || 0)} · 
        ${r.motivo || r.anomaly_metric || 'Valor atípico'}</span>
      </div>`).join('')
    : '<div class="muted">No se encontraron registros atípicos.</div>';
}

function renderTable(containerId, rows, columns, title) {
  const html = `
    <h3 style="margin-bottom:12px; color:#eff6ff;">${title}</h3>
    <table style="width:100%; border-collapse:collapse;">
      <thead><tr>${columns.map(c => `<th style="text-align:left; padding:8px; border-bottom:2px solid rgba(148,163,184,.35); color:#bfdbfe;">${c}</th>`).join('')}</tr></thead>
      <tbody>
        ${rows.slice(0, 8).map(r => `<tr style="border-bottom:1px solid rgba(148,163,184,.15);">${columns.map(c => `<td style="padding:8px; color:#dbeafe;">${r[c] ?? ''}</td>`).join('')}</tr>`).join('')}
      </tbody>
    </table>
  `;
  document.getElementById(containerId).innerHTML = html;
}

function toBins(values, bins = 10) {
  const v = values.filter(Number.isFinite).sort((a, b) => a - b);
  if (!v.length) return { counts: Array(bins).fill(0), edges: Array(bins + 1).fill(0), min: 0, max: 1 };
  const min = v[0];
  const max = v[v.length - 1] || min + 1;
  const width = (max - min) / bins || 1;
  const counts = Array(bins).fill(0);
  const edges = Array(bins + 1).fill(0);
  for (let i = 0; i <= bins; i += 1) edges[i] = min + width * i;
  v.forEach((val) => {
    const idx = Math.min(bins - 1, Math.max(0, Math.floor((val - min) / width)));
    counts[idx] += 1;
  });
  return { counts, edges, min, max };
}

function renderHistogram(containerId, values, label, formatter) {
  const { counts, edges } = toBins(values);
  const maxCount = Math.max(...counts, 1);
  const html = `<div style="display:grid; gap:8px;">${counts.map((count, i) => `
    <div style="display:grid; grid-template-columns: 70px 1fr 46px; gap:8px; align-items:center; font-size:12px; color:#dbeafe;">
      <span>${formatter(edges[i])}–${formatter(edges[i + 1])}</span>
      <div style="height:10px; background:rgba(148,163,184,.16); border-radius:999px; overflow:hidden;"><div style="height:100%; width:${(count / maxCount) * 100}%; background:linear-gradient(90deg,#38bdf8,#818cf8); border-radius:999px;"></div></div>
      <strong>${count}</strong>
    </div>
  `).join('')}</div>`;
  document.getElementById(containerId).innerHTML = html;
}

let mainData = [];
let selectedIndex = 0;

async function init() {
  try {
    // Cargar datos principales desde df_adjudicaciones.csv
    const adjudicaciones = await fetchText('../outputs/df_adjudicaciones.csv').then(parseCSV);
    mainData = adjudicaciones;
    
    // Cargar outliers
    const outliers = await fetchText('../outputs/outliers_award_amount.csv').then(parseCSV);
    
    // Cargar reporte de calidad
    const calidadReport = await fetchText('../outputs/reporte_calidad.csv').then(parseCSV);
    
    // Calcular métricas resumen
    const totalMonto = adjudicaciones.reduce((sum, row) => sum + Number(row.monto || row.award_amount || 0), 0);
    const avgMonto = totalMonto / (adjudicaciones.length || 1);
    const proveedoresUnicos = new Set(adjudicaciones.map(r => r.proveedor || r.supplier_names)).size;
    const calidadPct = calidadReport.length > 0 ? 
      ((adjudicaciones.length - calidadReport.filter(r => r.estado === 'incompleto').length) / adjudicaciones.length * 100) : 100;
    
    const summary = {
      total_monto: totalMonto,
      avg_monto: avgMonto,
      total_proveedores: proveedoresUnicos,
      calidad_pct: calidadPct
    };
    
    // Agrupar por proveedor para top proveedores
    const proveedorMap = {};
    adjudicaciones.forEach(row => {
      const prov = row.proveedor || row.supplier_names || 'Sin nombre';
      if (!proveedorMap[prov]) {
        proveedorMap[prov] = { proveedor: prov, monto_total: 0, contratos: 0 };
      }
      proveedorMap[prov].monto_total += Number(row.monto || row.award_amount || 0);
      proveedorMap[prov].contratos += 1;
    });
    const topProveedores = Object.values(proveedorMap).sort((a, b) => b.monto_total - a.monto_total);
    
    // Agrupar por entidad/comprador
    const entidadMap = {};
    adjudicaciones.forEach(row => {
      const ent = row.entidad || row.buyer_name || 'Sin entidad';
      if (!entidadMap[ent]) {
        entidadMap[ent] = { entidad: ent, monto_total: 0, contratos: 0 };
      }
      entidadMap[ent].monto_total += Number(row.monto || row.award_amount || 0);
      entidadMap[ent].contratos += 1;
    });
    const topEntidades = Object.values(entidadMap).sort((a, b) => b.monto_total - a.monto_total);
    
    // Renderizar componentes
    renderMetrics(summary, outliers, adjudicaciones.length);
    renderTopProveedores(topProveedores);
    renderAnomalies(outliers);
    
    // Histograma de montos
    const montos = adjudicaciones.map(r => Number(r.monto || r.award_amount || 0)).filter(v => v > 0);
    renderHistogram('histAward', montos, 'monto', (v) => 'S/ ' + Number(v).toLocaleString('es-PE', { maximumFractionDigits: 0 }));
    
    // Tablas
    renderTable('buyersTable', topEntidades, ['entidad', 'monto_total', 'contratos'], 'Top Entidades Compradoras');
    renderTable('proveedoresTable', topProveedores.slice(0, 8), ['proveedor', 'monto_total', 'contratos'], 'Top Proveedores');
    
    document.getElementById('statusValue').textContent = 'Activa';
    document.getElementById('lastUpdate').textContent = new Date().toLocaleString('es-PE');
    
  } catch (error) {
    console.error('Error:', error);
    document.getElementById('statusValue').textContent = 'Error';
    document.getElementById('metrics').innerHTML = `
      <article class="card" style="border-color:#ef4444;">
        <div class="label" style="color:#ef4444;">Error al cargar datos</div>
        <div class="metric">${error.message}</div>
        <div class="small muted">Verifica que los archivos existan en la carpeta outputs/</div>
      </article>`;
  }
}

init();