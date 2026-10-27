"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const registry = require("../parsers/registry.js");

const be550 = {id: "be", matches: (l) => l.href.startsWith("http://192.168.1.1/"), parse: () => ["be"]};
const other = {id: "other", matches: (l) => l.href.includes("router.lan"), parse: () => null};

test("selects the adapter matching the page URL", () => {
  assert.equal(registry.selectAdapter([be550, other], {href: "http://192.168.1.1/webpages/x"}).id, "be");
  assert.equal(registry.selectAdapter([be550, other], {href: "http://example.com/"}), null);
});

test("uses the adapter result when it recognises the layout", () => {
  const out = registry.collectClients({}, {href: "http://192.168.1.1/a"}, [be550], () => ["generic"]);
  assert.deepEqual(out, ["be"]);
});

test("falls back to the generic parser when no adapter matches or the adapter returns null", () => {
  assert.deepEqual(registry.collectClients({}, {href: "http://x/"}, [be550], () => ["generic"]), ["generic"]);
  assert.deepEqual(registry.collectClients({}, {href: "http://router.lan/"}, [other], () => ["generic"]), ["generic"]);
});
