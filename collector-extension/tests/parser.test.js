"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fixture = require("./fixtures/visible-table.json");
const be550Fixture = require("./fixtures/be550-visible-row.json");
const parser = require("../parser.js");

test("parses only explicit visible table fields", () => {
  const clients = parser.parseRows(fixture.headers, fixture.rows);
  assert.deepEqual(clients, [{
    mac: "aa:bb:cc:dd:ee:ff",
    ip: "192.168.1.24",
    reported_name: "Phone",
    band: "5_ghz",
    link_rate_mbps: 866,
    rx_rate_mbps: 780,
    tx_rate_mbps: 650,
    connected_seconds: 3723,
    active: true
  }]);
});

test("rejects an unrelated table instead of guessing", () => {
  assert.throws(
    () => parser.parseRows(["Name", "Address", "Speed"], [["x", "y", "fast"]]),
    /MAC/
  );
});

test("rejects unknown rate text instead of inventing a value", () => {
  assert.throws(
    () => parser.parseRows(["MAC Address", "Band", "Link Rate"], [["aabbccddeeff", "5 GHz", "Excellent"]]),
    /formát linkové rychlosti/
  );
});

test("normalizes common MAC formats", () => {
  assert.equal(parser.normalizeMac("AA.BB.CC.DD.EE.FF"), "aa:bb:cc:dd:ee:ff");
  assert.throws(() => parser.normalizeMac("AA-BB-CC-DD-EE-FF<script>"), /MAC/);
});

test("parses the verified BE550 visible row and expanded Tx/Rx detail", () => {
  assert.deepEqual(parser.parseTpLinkBe550Client(be550Fixture), {
    mac: "aa:bb:cc:dd:ee:ff",
    ip: "192.168.1.24",
    reported_name: "Test phone",
    band: "5_ghz",
    link_rate_mbps: null,
    rx_rate_mbps: 103,
    tx_rate_mbps: 360,
    connected_seconds: 3000,
    active: true
  });
});

test("keeps link rates null when the BE550 detail is not expanded", () => {
  const client = parser.parseTpLinkBe550Client({...be550Fixture, tx_rx_rate: null, connected_time: null});
  assert.equal(client.rx_rate_mbps, null);
  assert.equal(client.tx_rate_mbps, null);
  assert.equal(client.connected_seconds, null);
});
