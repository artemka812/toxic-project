# Узкий аудит frontend чата

Дата: 8 декабря 2026 года.

## Подтверждённый и исправленный дефект F-01

**Сценарий.** Участник читает старые сообщения и отправляет новое. WebSocket доставляет новое сообщение раньше, чем завершается POST /api/messages. Обработчик WebSocket вызывает addMessage(message) и сохраняет сообщение в Map. Затем обработчик успешного POST вызывает addMessage(message, true), чтобы показать отправленное сообщение внизу ленты. Исходный код возвращался сразу после обнаружения дубликата, проигнорировав forceBottom.

**Причина.** Проверка повторной доставки объединялась с проверкой невалидного входа. Одинаковый идентификатор корректно предотвращал повторное добавление сообщения, но одновременно отменял отдельное требование принудительной прокрутки.

До исправления, static/app.js, функция addMessage:

```javascript
if (!message || !Number.isInteger(message.id) || messages.has(message.id)) return;
messages.set(message.id, message);
renderMessages(forceBottom);
```

После исправления:

```javascript
if (!message || !Number.isInteger(message.id)) return;
if (messages.has(message.id)) {
  if (forceBottom) renderMessages(true);
  return;
}
messages.set(message.id, message);
renderMessages(forceBottom);
```

Сообщение по-прежнему не добавляется повторно. Только для явного forceBottom сохраняется вызов существующего renderMessages(true), который в рабочем коде прокручивает messagesNode к messagesNode.scrollHeight.

## Воспроизведение и регрессионная проверка

Команды из корня проекта:

```text
node --test tests/chat_ui_logic.test.cjs
node --check static/app.js
```

Новый тест **не копирует реализацию** addMessage. Он читает static/app.js, извлекает настоящую функцию и исполняет её в node:vm. В окружение передаются Map и spy renderMessages. Для сценария POST после WebSocket Map уже содержит сообщение с тем же id, а forceBottom равен true.

До исправления: 2 теста прошли, 1 завершился AssertionError: `forceBottom must survive duplicate delivery`, фактические вызовы `[]`, ожидаемые `[true]`. Вывод сохранён в frontend-node-before.txt рядом с запиской.

После исправления: все 3 теста прошли. Вывод сохранён в frontend-node-after.txt. Проверены вставка нового сообщения, отсутствие повторного отображения обычного дубликата и сохранение forceBottom для дубликата после POST. node --check также завершился с кодом 0.

Это проверка чистой логики настоящей JS-функции. Она подтверждает вызов принудительного отображения, **но не является браузерной проверкой координат прокрутки, клавиатуры или обмена между двумя реальными сеансами**.

## Обработчики ввода и клавиатуры

Исходный snapshot сохранён как frontend-before.js. Обработчики ввода и Enter уже присутствовали до текущего исправления; их отсутствие дефектом не считается:

```javascript
input.addEventListener("input", () => {
  errorBox.hidden = true;
  noteBox.hidden = true;
  updateInput();
});
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!button.disabled) form.requestSubmit();
  }
});
```

По чтению кода updateInput пересчитывает длину, включает/отключает отправку, меняет высоту поля и вызывает saveDraft. Shift+Enter не перехватывается и остаётся штатным переносом строки textarea. Это чтение кода, не интерактивный тест.

## Неподтверждённые гипотезы и граница проверки

Гипотезы о сбросе scrollTop при replaceChildren и потере выделения сообщения при новом входящем сообщении **не подтверждены** и не должны включаться в документ как воспроизведённые или исправленные дефекты.

Попытка открыть изолированный браузерный DOM-стенд была остановлена пользователем физической клавишей Escape. После этого Computer Use не вызывался. Сервер стенда остановлен. Результатов browser-before.json / browser-after.json нет. Рядом остались serve_frontend_audit.py и frontend-audit.html как неиспользованный в этой проверке диагностический стенд; они не входят в проект и его тесты.
