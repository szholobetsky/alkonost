"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { loadApp } = require("./helpers");

test("keepHistoryKey() is one per project and job, '*' for List and bare files", () => {
  const app = loadApp();
  assert.equal(app.keepHistoryKey("p1", "train"), "alkonost-keep-history:p1:train");
  assert.equal(app.keepHistoryKey("p1", ""), "alkonost-keep-history:p1:*");
  assert.notEqual(app.keepHistoryKey("p1", "a"), app.keepHistoryKey("p2", "a"));
});

test("keepCleanLog() keeps only what the keep command printed (no Settings steps, no echo)", () => {
  const app = loadApp();
  const log = ["$ 1bcoder --scriptapply s.txt --model m", "─── Step [1] line 1 ───", "/param temperature 0.3",
               "[param] temperature = 0.3", "─── Step [2] line 2 ───", "/flow keep status train",
               "PYTHON FACTS (measured by a program - exact):", "  state: RUNNING", "now: 2026-11-18 00:52",
               "script complete", ""].join("\n");
  assert.equal(app.keepCleanLog(log), "PYTHON FACTS (measured by a program - exact):\n  state: RUNNING\nnow: 2026-11-18 00:52");
});

test("keepCleanLog() without step headers drops the command line and trailing blanks", () => {
  const app = loadApp();
  assert.equal(app.keepCleanLog("$ 1bcoder --scriptapply x\nstate: RUNNING\nnow: 12:00\n\n"), "state: RUNNING\nnow: 12:00");
  assert.equal(app.keepCleanLog("no command line\n"), "no command line");
  assert.equal(app.keepCleanLog(""), "");
});

test("keepAppend() adds newest last and never twice for the same launch", () => {
  const app = loadApp();
  let h = app.keepAppend("", "L1", "18.11 10:00", "/flow keep status a", "RUNNING");
  assert.ok(h.startsWith("──── 18.11 10:00  /flow keep status a  #L1\nRUNNING"));
  h = app.keepAppend(h, "L2", "18.11 10:05", "/flow keep a where are we?", "30 %");
  assert.ok(h.indexOf("#L1") < h.indexOf("#L2"));
  assert.equal(app.keepAppend(h, "L2", "later", "again", "again"), h);   // a reload replays the log: no double
});

test("keepNameFromPath() suggests a plain job name from a file", () => {
  const app = loadApp();
  assert.equal(app.keepNameFromPath("runs/train run.log"), "train_run");
  assert.equal(app.keepNameFromPath("C:\\logs\\exp19.2_panteon.log"), "exp19.2_panteon");
  assert.equal(app.keepNameFromPath(".hidden"), "");
});

test("projectLabel() shows the path from the start folder, the start folder as '. (name)'", () => {
  const app = loadApp();
  assert.equal(app.projectLabel({ name: "simrgl", rel: "." }), ". (simrgl)");
  assert.equal(app.projectLabel({ name: "work_229", rel: "exp19.2/work_229" }), "exp19.2/work_229");
  assert.equal(app.projectLabel({ name: "old" }), "old");            // a server without rel
});
