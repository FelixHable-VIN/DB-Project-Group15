"use strict";
// Draws every <canvas data-chart="name"> from the JSON in #chart-data.
(() => {
  const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
  const INK = "#191919", INK_2 = "#5c5f63", GRID = "#e8eaed", SURFACE = "#ffffff";
  const data = JSON.parse(document.getElementById("chart-data").textContent);

  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12;
  Chart.defaults.color = INK_2;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.animation = false;

  // Writes the value at the end of each horizontal bar.
  const endLabels = {
    id: "endLabels",
    afterDatasetsDraw(chart, _args, options) {
      if (!options.show) return;
      const { ctx } = chart;
      ctx.save();
      ctx.fillStyle = INK;
      ctx.font = `12px ${Chart.defaults.font.family}`;
      ctx.textBaseline = "middle";
      chart.getDatasetMeta(0).data.forEach((bar, i) => {
        ctx.fillText(`${chart.data.datasets[0].data[i]}${options.unit}`, bar.x + 6, bar.y);
      });
      ctx.restore();
    },
  };

  const wrap = (text, width) => {
    const lines = [""];
    for (const word of String(text).split(" ")) {
      if ((lines.at(-1) + " " + word).trim().length > width && lines.at(-1)) lines.push(word);
      else lines[lines.length - 1] = (lines.at(-1) + " " + word).trim();
    }
    return lines;
  };

  function config(spec) {
    const unit = spec.unit || "";
    const horizontal = spec.type === "bars";
    const stacked = spec.type === "stacked";
    const datasets = spec.series.map((series, i) => {
      const color = SERIES[series.slot ?? i];
      if (spec.type === "daily" && i === 1) {
        return { type: "line", label: series.label, data: series.values, borderColor: SERIES[1],
                 backgroundColor: SERIES[1], borderWidth: 2, pointRadius: 0, pointHoverRadius: 4,
                 borderJoinStyle: "round", order: 0 };
      }
      return { label: series.label, data: series.values, backgroundColor: color, maxBarThickness: 24, order: 1,
               borderColor: SURFACE, borderSkipped: false,
               borderWidth: stacked ? { top: 2 } : 0,
               borderRadius: stacked ? 0 : horizontal ? { topRight: 4, bottomRight: 4 } : { topLeft: 4, topRight: 4 } };
    });
    const values = { beginAtZero: true, stacked, border: { display: false }, grid: { color: GRID },
                     ticks: { maxTicksLimit: 6, precision: 0, callback: (v) => `${v}${unit}` } };
    const names = { stacked, grid: { display: false }, border: { color: "#c9ced3" },
                    ticks: horizontal
                      ? { autoSkip: false, color: INK, callback(v) { return wrap(this.getLabelForValue(v), 26); } }
                      : { maxRotation: 0, autoSkipPadding: 14 } };
    return {
      type: "bar",
      data: { labels: spec.labels, datasets },
      plugins: [endLabels],
      options: {
        indexAxis: horizontal ? "y" : "x",
        layout: { padding: { right: horizontal ? 48 : 0 } },
        interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
        scales: horizontal ? { x: values, y: names } : { x: names, y: values },
        plugins: {
          endLabels: { show: horizontal, unit },
          legend: { display: datasets.length > 1, position: "top", align: "start",
                    labels: { boxWidth: 10, boxHeight: 10, color: INK, sort: (a, b) => a.datasetIndex - b.datasetIndex } },
          tooltip: {
            callbacks: {
              title: (items) => items[0].label.replaceAll(",", " "),
              label: (item) => ` ${item.dataset.label}: ${item.formattedValue}${unit}`,
              footer: (items) => {
                if (stacked && items.length > 1) return `Total: ${items.reduce((sum, i) => sum + i.raw, 0)}`;
                if (spec.notes) return `${spec.notes[items[0].dataIndex]} items implanted`;
                return "";
              },
            },
          },
        },
      },
    };
  }

  document.querySelectorAll("canvas[data-chart]").forEach((canvas) => {
    const spec = data[canvas.dataset.chart];
    if (!spec) return;
    // Two lines of label need 36 px per bar.
    if (spec.type === "bars") canvas.parentElement.style.height = `${spec.labels.length * 36 + 40}px`;
    new Chart(canvas, config(spec));
  });
})();
