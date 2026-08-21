"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const workflow = require("../workflow.js");

const collapsedTarget = {
  mac: "aa:bb:cc:dd:ee:ff",
  reported_name: "Cílový telefon",
  rx_rate_mbps: null,
  tx_rate_mbps: null,
};

const expandedOtherDevice = {
  mac: "11:22:33:44:55:66",
  reported_name: "Jiný notebook",
  rx_rate_mbps: 640,
  tx_rate_mbps: 520,
};

test("marks only clients with both finite Tx/Rx rates as ready", () => {
  assert.deepEqual(
    workflow.calibrationTargets([collapsedTarget, expandedOtherDevice]),
    [
      {
        label: "Cílový telefon · AA:BB:CC:DD:EE:FF",
        mac: "aa:bb:cc:dd:ee:ff",
        ready: false,
      },
      {
        label: "Jiný notebook · 11:22:33:44:55:66",
        mac: "11:22:33:44:55:66",
        ready: true,
      },
    ],
  );
});

test("rejects a collapsed target even when another client has visible Tx/Rx", () => {
  assert.throws(
    () => workflow.requireCalibrationTarget(
      [collapsedTarget, expandedOtherDevice],
      collapsedTarget.mac,
    ),
    /cílového zařízení Cílový telefon.*rozbalte „Více“/i,
  );
});

test("returns the exact selected target and accepts case-insensitive MAC", () => {
  assert.equal(
    workflow.requireCalibrationTarget(
      [collapsedTarget, expandedOtherDevice],
      "11:22:33:44:55:66".toUpperCase(),
    ),
    expandedOtherDevice,
  );
});

test("rejects a target that disappeared from the visible table", () => {
  assert.throws(
    () => workflow.requireCalibrationTarget(
      [expandedOtherDevice],
      collapsedTarget.mac,
    ),
    /už není ve viditelné tabulce/i,
  );
});

test("requires an explicit target MAC", () => {
  assert.throws(
    () => workflow.requireCalibrationTarget([expandedOtherDevice], ""),
    /vyberte konkrétní cílové zařízení/i,
  );
});

test("burst sends the whole series and spaces every gap but the last", async () => {
  const sent = [];
  const slept = [];
  const results = await workflow.runBurst({
    send: (index) => {
      sent.push(index);
      return Promise.resolve({sample: index});
    },
    sleep: (ms) => {
      slept.push(ms);
      return Promise.resolve();
    },
    onProgress: () => {},
  });

  assert.deepEqual(sent, [1, 2, 3, 4]);
  assert.equal(slept.length, 3);
  assert.deepEqual(new Set(slept), new Set([workflow.BURST_INTERVAL_MS]));
  assert.deepEqual(results, [{sample: 1}, {sample: 2}, {sample: 3}, {sample: 4}]);
});

test("burst collects enough samples to satisfy the backend minimum", () => {
  assert.ok(workflow.BURST_SAMPLES >= 4);
});

test("burst stops at the first failed sample instead of sending a partial series", async () => {
  const sent = [];
  await assert.rejects(
    workflow.runBurst({
      send: (index) => {
        sent.push(index);
        if (index === 2) throw new Error("cíl zmizel z tabulky");
        return Promise.resolve({sample: index});
      },
      sleep: () => Promise.resolve(),
    }),
    /cíl zmizel z tabulky/,
  );
  assert.deepEqual(sent, [1, 2]);
});

test("burst rejects a nonsensical sample count", async () => {
  await assert.rejects(
    workflow.runBurst({send: () => {}, sleep: () => {}, samples: 0}),
    /positive whole sample count/,
  );
});
