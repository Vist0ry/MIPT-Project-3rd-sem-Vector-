// Графики зарплат
const data = JSON.parse(document.getElementById('chart-data').textContent);
const blue = '#3855df';
const green = '#07876e';
const red = '#d15a4f';
const format = value => value.toLocaleString('ru-RU', {maximumFractionDigits: 1});
const compact = () => window.innerWidth < 580;

Chart.defaults.font.family = '"Segoe UI", Arial, sans-serif';
Chart.defaults.color = '#526681';
Chart.defaults.animation = false;

const valueLabels = {
  id: 'valueLabels',
  afterDatasetsDraw(chart) {
    const ctx = chart.ctx;
    ctx.save();
    ctx.fillStyle = '#26385b';
    ctx.font = '600 ' + (compact() ? 10 : 13) + 'px "Segoe UI"';
    ctx.textAlign = 'center';
    chart.getDatasetMeta(0).data.forEach((point, index) => {
      const value = chart.data.datasets[0].data[index];
      const isRate = chart.canvas.id === 'change';
      let label = format(value);
      if (isRate && value > 0) label = '+' + label;
      if (compact() && chart.canvas.id === 'trend' && index % 2) return;
      const x = Math.max(19, Math.min(point.x, chart.width - 18));
      if (compact() && chart.canvas.id === 'trend' && index === 4) {
        ctx.fillText(label, x, point.y + 17);
      } else {
        ctx.fillText(label, x, point.y + (value < 0 ? 15 : -11));
      }
    });
    ctx.restore();
  }
};

function plot(id, type, labels, values, colors, scale) {
  const isRate = id === 'change';
  const line = type === 'line';
  const canvas = document.getElementById(id);
  const dataset = {
    data: values, backgroundColor: colors, borderRadius: 6, maxBarThickness: 85,
    borderColor: blue, borderWidth: line ? 3 : 0, pointRadius: 4,
    pointBackgroundColor: 'white', pointHoverRadius: 6, tension: 0, fill: line
  };
  if (line) {
    const gradient = canvas.getContext('2d').createLinearGradient(0, 0, 0, 240);
    gradient.addColorStop(0, 'rgba(62,94,239,0.22)');
    gradient.addColorStop(1, 'rgba(62,94,239,0)');
    dataset.backgroundColor = gradient;
  }
  new Chart(canvas, {
    type, data: {labels, datasets: [dataset]}, plugins: [valueLabels],
    options: {
      responsive: true, maintainAspectRatio: false,
      layout: {padding: {top: 18, right: line ? 20 : 2}},
      interaction: {intersect: false, mode: 'index'},
      plugins: {
        legend: {display: false},
        tooltip: {callbacks: {
          label: ctx => isRate ? format(ctx.raw) + ' %' : Math.round(ctx.raw * 1000).toLocaleString('ru-RU') + ' ₽'
        }}
      },
      scales: {
        x: {grid:{display:false}, border:{display:false}, ticks:{
          font:{size: compact() ? 10 : 12}, maxRotation: 0, autoSkip: false,
          callback: (v, i) => {
            if (id === 'places') {
              if (compact() && i === 1) return ['Санкт-', 'Петербург'];
              return labels[i].split(' ');
            }
            if (compact() && line && i % 2) return '';
            if (compact() && isRate) return [labels[i].split(' ')[0], labels[i].slice(-2)];
            return labels[i].split(' ');
          }
        }},
        y: {...scale, border: {display:false}, ticks: {maxTicksLimit: 6},
          grid: {color: ctx => ctx.tick.value === 0 ? '#99a9c1' : '#e5ebf5'}}
      }
    }
  });
}
plot('trend', 'line', data.labels, data.series.map(v => v/1000), blue, {grace:'15%'});
plot('places', 'bar', data.places, data.values.map(v => v/1000), [blue,'#7186ed','#99aaf4'], {beginAtZero:true});
plot('change', 'bar', data.labels.slice(1), data.changes, data.changes.map(v => v < 0 ? red : green), {grace:'20%',beginAtZero:true});
