const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "static", "app.js"), "utf8");
const start = source.indexOf("  function addMessage(");
const end = source.indexOf("\n  async function loadHistory(", start);
assert.ok(start >= 0 && end > start, "The actual addMessage function must be available");
const addMessageSource = source.slice(start, end);

function execute(message, forceBottom, existing = []) {
  const messages = new Map(existing);
  const renders = [];
  vm.runInNewContext(`${addMessageSource}\naddMessage(message, forceBottom);`, {
    messages, message, forceBottom,
    renderMessages: force => renders.push(force),
  });
  return { messages, renders };
}

test("a new message is inserted and rendered once", () => {
  const message = { id: 17, text: "Новое сообщение" };
  const result = execute(message, false);
  assert.equal(result.messages.get(17), message);
  assert.deepEqual(result.renders, [false]);
});

test("a duplicate WebSocket message does not insert or render twice", () => {
  const original = { id: 17, text: "Уже получено по WebSocket" };
  const result = execute({ ...original }, false, [[17, original]]);
  assert.equal(result.messages.size, 1);
  assert.equal(result.messages.get(17), original);
  assert.deepEqual(result.renders, []);
});

test("a POST response following WebSocket delivery still requests forced scrolling", () => {
  const original = { id: 17, text: "Моё отправленное сообщение" };
  const result = execute({ ...original }, true, [[17, original]]);
  assert.equal(result.messages.size, 1, "The message must remain deduplicated");
  assert.equal(result.messages.get(17), original);
  assert.deepEqual(result.renders, [true], "forceBottom must survive duplicate delivery");
});
