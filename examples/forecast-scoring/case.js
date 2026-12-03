(function () {
  "use strict";

  // A deliberately synthetic calibration. No hidden workloads or anchors.
  const calibration = { elite: 0.4, strong: 0.6, weak: 1.0, tail: 1.6 };
  const xTruth = [0.15, 0.5, 1.1, 1.4, 1.05, 0.65, 0.2, 0.45];
  const yTruth = [-0.3, 0.05, 0.2, 0.45, 0.28, 0.08, -0.15, -0.35];
  const xInitial = [1.47, 1.87, 2.56, 2.92, 2.50, 2.01, 1.53, 1.84];
  const yInitial = [1.22, 1.50, 1.56, 1.78, 1.67, 1.40, 1.22, 1.11];
  const priorResiduals = [0.18, 0.25, 0.21, 0.24];
  const mean = values => values.reduce((sum, value) => sum + value, 0) / values.length;
  const learnedBias = mean(priorResiduals);
  const slots = xTruth.map((x, slot) => ({
    workload_id: "synthetic-next-day",
    timestamp: "2030-01-02 " + String(Math.floor(slot / 2)).padStart(2, "0") +
      (slot % 2 ? ":30:00" : ":00:00"),
    slot, x, y: yTruth[slot]
  }));
  const key = row => [row.workload_id, row.timestamp, row.slot].join("|");

  function predict(correction) {
    return slots.map((row, i) => ({
      workload_id: row.workload_id,
      timestamp: row.timestamp,
      slot: row.slot,
      x: xInitial[i] - correction,
      y: yInitial[i] - correction
    }));
  }

  function maeXY(truth, predictions) {
    if (!truth.length || predictions.length !== truth.length) throw new Error("目标行数不匹配");
    const byKey = new Map(predictions.map(row => [key(row), row]));
    if (byKey.size !== truth.length || new Set(truth.map(key)).size !== truth.length) {
      throw new Error("目标行键重复");
    }
    const errors = truth.map(row => {
      const match = byKey.get(key(row));
      if (!match || ![row.x, row.y, match.x, match.y].every(Number.isFinite)) {
        throw new Error("目标行缺失或存在非有限值");
      }
      return (Math.abs(match.x - row.x) + Math.abs(match.y - row.y)) / 2;
    });
    return mean(errors);
  }

  function score(mae, mode) {
    if (!Number.isFinite(mae) || mae < 0) throw new Error("无效 MAE");
    const { elite, strong, weak, tail } = calibration;
    if (mae <= elite) return 70;
    if (mae < strong) return 50 + 20 * (strong - mae) / (strong - elite);
    if (mode === "legacy") return mae >= weak ? 0 : 50 * (weak - mae) / (weak - strong);
    if (mae < weak) return 10 + 40 * (weak - mae) / (weak - strong);
    if (mae < tail) return 2 + 8 * (tail - mae) / (tail - weak);
    return 2 * tail / mae;
  }

  function compare(correction = learnedBias) {
    const runs = [predict(0), predict(correction)].map(predictions => {
      const mae = maeXY(slots, predictions);
      return { predictions, mae, legacy: score(mae, "legacy"), revised: score(mae, "revised") };
    });
    return { baseline: runs[0], improved: runs[1] };
  }

  const fmt = number => number.toFixed(3);

  function verify() {
    const assert = require("node:assert/strict");
    const { baseline, improved } = compare();
    const near = (actual, expected, tolerance = 1e-9) =>
      assert.ok(Math.abs(actual - expected) <= tolerance, actual + " != " + expected);
    near(learnedBias, 0.22);
    near(baseline.mae, 1.4);
    near(improved.mae, 1.18);
    assert.deepEqual([baseline.legacy, improved.legacy], [0, 0]);
    near(baseline.revised, 4.66666666666667);
    near(improved.revised, 7.6);
    assert.deepEqual(baseline.predictions.map(key), improved.predictions.map(key));
    near(maeXY(slots, [...improved.predictions].reverse()), improved.mae);
    assert.throws(() => maeXY(slots, improved.predictions.slice(1)), /行数/);
    assert.throws(() => maeXY(slots, [...improved.predictions.slice(1), improved.predictions[1]]), /重复/);
    assert.throws(() => maeXY(slots, [{ ...improved.predictions[0], slot: 99 }, ...improved.predictions.slice(1)]), /缺失/);
    assert.throws(() => maeXY(slots, [{ ...improved.predictions[0], x: Infinity }, ...improved.predictions.slice(1)]), /非有限/);
    for (const mode of ["legacy", "revised"]) {
      for (const bad of [-1, Infinity, NaN]) assert.throws(() => score(bad, mode), /无效/);
      near(score(0, mode), 70);
      near(score(calibration.strong, mode), 50);
      near(score(calibration.elite, mode), 70);
      for (const knot of Object.values(calibration)) {
        near(score(knot + 1e-7, mode), score(knot - 1e-7, mode), 3e-5);
      }
      for (let n = 1; n <= 1000; n += 1) {
        const previous = score((n - 1) / 100, mode);
        const next = score(n / 100, mode);
        assert.ok(next >= 0 && next <= 70 && next <= previous + 1e-9, mode);
      }
    }
    near(score(calibration.weak, "revised"), 10);
    near(score(calibration.tail, "revised"), 2);
    near(score(16, "revised"), 0.2);
    console.table([baseline, improved].map((run, index) => ({
      case: index ? "B: corrected" : "A: initial",
      MAE: fmt(run.mae), "old / 70": fmt(run.legacy), "new / 70": fmt(run.revised)
    })));
    console.log("PASS: fixed rows, invalid inputs, anchors, continuity, monotonicity");
  }

  if (typeof document === "undefined") {
    if (process.argv.includes("--check")) verify();
    else console.log(JSON.stringify(compare(), null, 2));
    return;
  }

  const byId = id => document.getElementById(id);
  const slider = byId("correction");
  const svgNS = "http://www.w3.org/2000/svg";
  const swatches = { truth: "#e9edf6", base: "#f3a866", improved: "#63dfcc", legacy: "#f3a866", revised: "#63dfcc" };

  function svgElement(parent, name, attributes, label) {
    const element = document.createElementNS(svgNS, name);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    if (label !== undefined) element.textContent = label;
    parent.append(element);
    return element;
  }

  function chart(id, xRange, yRange, xTicks, yTicks, xLabel) {
    const canvas = byId(id);
    canvas.replaceChildren();
    const x = value => 50 + (value - xRange[0]) / (xRange[1] - xRange[0]) * 444;
    const y = value => 194 - (value - yRange[0]) / (yRange[1] - yRange[0]) * 174;
    for (const tick of yTicks) {
      svgElement(canvas, "line", { x1: 50, x2: 494, y1: y(tick), y2: y(tick), class: "grid" });
      svgElement(canvas, "text", { x: 41, y: y(tick) + 4, "text-anchor": "end" }, tick);
    }
    for (const tick of xTicks) {
      svgElement(canvas, "text", { x: x(tick), y: 215, "text-anchor": "middle" }, tick);
    }
    svgElement(canvas, "text", { x: 494, y: 235, "text-anchor": "end" }, xLabel);
    const line = (pairs, color, dash = "") => svgElement(canvas, "polyline", {
      points: pairs.map(([a, b]) => x(a) + "," + y(b)).join(" "),
      fill: "none", stroke: color, "stroke-width": 2.6, "stroke-dasharray": dash,
      "stroke-linejoin": "round"
    });
    const dot = (a, b, color) => svgElement(canvas, "circle", {
      cx: x(a), cy: y(b), r: 5.5, fill: color, stroke: "#141b2b", "stroke-width": 2
    });
    return { line, dot };
  }

  function draw({ baseline, improved }) {
    const prediction = chart("prediction", [0, 7], [0, 3], [0, 1, 2, 3, 4, 5, 6, 7], [0, 1, 2, 3], "半小时时段");
    prediction.line(slots.map(row => [row.slot, row.x]), swatches.truth, "4 5");
    prediction.line(baseline.predictions.map(row => [row.slot, row.x]), swatches.base);
    prediction.line(improved.predictions.map(row => [row.slot, row.x]), swatches.improved);

    const curves = chart("curves", [0.75, 2.05], [0, 36], [0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2], [0, 10, 20, 30], "MAE（越小越好）");
    const domain = Array.from({ length: 131 }, (_, i) => (75 + i) / 100);
    curves.line(domain.map(mae => [mae, score(mae, "legacy")]), swatches.legacy, "5 5");
    curves.line(domain.map(mae => [mae, score(mae, "revised")]), swatches.revised);
    for (const mode of ["legacy", "revised"]) {
      for (const run of [baseline, improved]) curves.dot(run.mae, run[mode], swatches[mode]);
    }
  }

  function render() {
    const correction = Number(slider.value);
    const data = compare(correction);
    const { baseline, improved } = data;
    byId("correction-value").textContent = correction.toFixed(2);
    byId("mae").textContent = fmt(baseline.mae) + " → " + fmt(improved.mae);
    byId("legacy").textContent = fmt(baseline.legacy) + " → " + fmt(improved.legacy);
    byId("revised").textContent = fmt(baseline.revised) + " → " + fmt(improved.revised);
    let message = "同一组预测在两版评分中复算。";
    if (correction === 0) message = "A 和 B 完全相同，两版评分都不会产生变化。";
    else if (improved.legacy === baseline.legacy) message = "B 的误差下降，但仍落在旧规则的零分区。连续弱分段已经能区分 A 和 B。";
    else message = "B 已跨过旧规则的弱参考线，两版评分现在都能区分 A 和 B。";
    byId("diagnostic").textContent = message;
    draw(data);
    byId("audit-rows").replaceChildren(...slots.map((row, index) => {
      const tr = document.createElement("tr");
      const a = baseline.predictions[index];
      const b = improved.predictions[index];
      [row.timestamp.slice(11, 16), row.x, a.x, b.x, row.y, a.y, b.y].forEach(value => {
        const cell = document.createElement("td");
        cell.textContent = typeof value === "number" ? fmt(value) : value;
        tr.append(cell);
      });
      return tr;
    }));
  }

  slider.addEventListener("input", render);
  document.querySelectorAll("[data-correction]").forEach(button => {
    button.addEventListener("click", () => {
      slider.value = button.dataset.correction;
      render();
    });
  });
  render();
})();
