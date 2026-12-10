# SciAudit — проверка утверждений по научным статьям

SciAudit загружает статью, находит доказательства через BM25 и проверяет утверждение с помощью LLM. Общий CLI запускает агента с self-check или однопроходный baseline.

## Задача

Для каждого научного утверждения (`claim`) получить **полный текст статьи** и самостоятельно найти подтверждающие, ограничивающие или опровергающие фрагменты (`evidence`). Затем определить один из вердиктов `warranted`, `overclaimed`, `contradicted`, `insufficient`, обосновать его и сохранить ответ в JSONL.

Сравните независимую ручную разметку, **один вызов обычной LLM** и ваш **многошаговый агент**. Для ответов LLM и агента сохраняйте неизменённую и исправленную человеком версии. Итоговую разметку независимым образом проверяет другой студент. Отдельно исследуйте устойчивость агента при смыслосохраняющих изменениях входа.

## Структура проекта

- `src/paper_loader.py` — загрузка статьи, представленной полным набором текстовых и табличных блоков.
- `src/retrieval.py` — самостоятельный поиск релевантных блоков статьи, **без готового evidence на входе**.
- `src/baseline.py` — один вызов LLM с полной статьёй и `claim`.
- `src/agent.py` — отдельные этапы retrieval → verdict → self-check с сохранением промежуточных результатов.
- `src/validation.py` — контроль формата данных и существования ссылок на блоки `bid`.
- `run.py` — единый CLI-запуск baseline/agent.
- `scripts/validate.py` проверяет файлы и ссылки на блоки, `scripts/check_submission.py` проверяет комплектность JSONL, `scripts/score.py` сравнивает метрики.
- `requirements.txt` — зависимости ваших реализаций.
- `reports/report.md`, `reports/contributions.md` — исследовательский отчёт и личный вклад участников.
- `tests/` — собственные тесты команды.

## Материалы проекта

- [Исследовательский отчёт](reports/report.md) — результаты на 18 утверждениях из трёх статей, контрольная оценка на LoCoMo и ручное сравнение на шести утверждениях статьи № 50.
- [Устойчивость](reports/robustness.md) — 16 вариантов входа и результаты сверки перефразирований.
- [Вклад участников](reports/contributions.md) — распределение задач и перекрёстной проверки.
- [Источники](reports/report.md#литература) и [подготовка статьи № 50](docs/participant-1.md).

## Формат данных

- `schemas/paper.schema.json`: статья в JSON с упорядоченными `blocks` и уникальными внутри статьи `bid`.
- `schemas/claim_input.schema.json`: JSONL-вход `instance_id`, `paper_id`, `article_path`, `claim`. Во входе **нет** правильной метки или предварительно найденного evidence.
- `schemas/prediction.schema.json`: результат `verdict`, `confidence`, `predicted_eids`, `issue_tags`, `rationale_short`. **`predicted_eids` содержит `bid` блоков статьи** — это сохранённое для единообразия название поля, не отдельный набор `eid`.
- `schemas/student_annotation.schema.json`: разметка человека, исправления и согласованная версия (`supporting_eids` также содержит `bid`).
- `schemas/review.schema.json`: независимая проверка другим участником.

Формат `.jsonl`: один JSON-объект в одной строке, UTF-8. Все строки, относящиеся к одному утверждению, имеют один `instance_id`. `article_path` указывает на путь от корня проекта. Для реальных статей заполните `data/papers/`, а материалы для сдачи — `data/submission/`. Не копируйте синтетические примеры как реальные результаты.

В `data/submission/` сохранены реальные входы, разметка, рецензии и ответы моделей. В `data/robustness/` лежат входы, манифест, копии статей с изменённым оформлением и прогнозы для проверки устойчивости. В `data/examples/` сохранены синтетические примеры формата.

## Команды запуска

```bash
python -m pip install -r requirements.txt
python run.py --method baseline --input data/submission/inputs.jsonl --output outputs/llm_raw.jsonl
python run.py --method agent --input data/submission/inputs.jsonl --output outputs/agent_raw.jsonl
python scripts/score.py --gold data/submission/final_annotations.jsonl --pred outputs/agent_raw.jsonl
```

Для повторного прогона используйте готовый `data/submission/inputs.jsonl` и задайте `LLM_API_KEY` в окружении. На синтетическом примере используйте `data/examples/inputs.jsonl` в качестве входа.

Для проверки данных перед сдачей:

```bash
python scripts/validate.py --kind paper --path data/papers/2025.emnlp-main.1006.json
python scripts/validate.py --kind prediction --path data/submission/agent_raw.jsonl --inputs data/submission/inputs.jsonl
python scripts/check_submission.py --data-dir data/submission
```

При оценке метрик `score.py` проверяет ссылки эталонной разметки по статьям из
`inputs.jsonl` рядом с файлом `--gold`. Для другого расположения передайте `--inputs PATH`.

### Оценка сохранённых результатов

Пересчёт итоговых метрик использует сохранённые ответы. API-ключ для этого не требуется.

```bash
python3 scripts/score.py \
  --gold data/submission/final_annotations.jsonl \
  --baseline data/submission/llm_raw.jsonl \
  --before logs/agent-resume-ihy3pvid/agent-agent_raw.before.jsonl \
  --after data/submission/agent_raw.jsonl \
  --manifest data/robustness/manifest.jsonl \
  --variants data/robustness/predictions.jsonl
```

Метрики по evidence считаются по всем ссылкам (micro precision и micro recall).
Знаменатель recall включает ссылки из всей итоговой разметки, в том числе для сбоев и
пропущенных запусков. Отдельно выводятся accuracy среди успешных прогнозов и accuracy
по всему ожидаемому набору. При нулевом знаменателе значение метрики равно `null`.
Сравнение self-check использует только случаи с валидными прогнозами на обоих этапах
и показывает исключённые ID. Сравнение устойчивости использует пары с двумя валидными
ответами и выводит отсутствующие пары отдельно. Технические журналы позволяют отличить
сбой запуска от отсутствующей строки при подсчёте покрытия.

Синтетический пример оценки с преобразованиями:

```bash
python scripts/score.py --gold data/examples/final_annotations.jsonl --baseline data/examples/llm_raw.jsonl --after data/examples/agent_raw.jsonl --manifest data/examples/robustness_manifest_complete.example.jsonl --variants data/examples/robustness_predictions.example.jsonl
```

Не коммитьте API-ключи, секреты и полные тексты статей без права на распространение.

## Клиент LLM и границы модулей

Общий клиент находится в `src/llm_client.py`. Он принимает `system_prompt` и
`user_prompt` через `complete_json(...)` и возвращает разобранный JSON-ответ модели.
Поддерживаются OpenAI-совместимые chat-completions API. Настройки берутся из
переменных окружения: `LLM_MODEL` (по умолчанию `gpt-4o-mini`), `LLM_BASE_URL`
(по умолчанию `https://api.openai.com/v1`), `LLM_API_KEY` (обязателен для запроса)
и `LLM_TIMEOUT_SECONDS` (по умолчанию `60`). Ключ передаётся только в HTTP-заголовке;
клиент не пишет его в логи. Ошибки API (`LLMAPIError`), тайм-аут (`LLMTimeoutError`)
и некорректный JSON ответа модели (`json.JSONDecodeError`) различимы и доходят до
вызывающего кода. Транспорт можно заменить аргументом `transport` в тестах.

`src.verification.verify(claim, candidates, client)` принимает утверждение с полем
`text` и ранжированный список блоков с уникальными `bid` и исходным `text`; делает один
вызов `client.complete_json` и возвращает поля прогноза без `instance_id`. Оркестратор
добавляет `instance_id` и проверяет результат по `schemas/prediction.schema.json`, в том
числе проверяет, что `predicted_eids` ссылаются только на переданные `bid`.

`src.baseline.run_baseline(claim, paper, client)` делает один независимый запрос с
утверждением и всеми упорядоченными блоками полной статьи. При необходимости можно
задать `LLM_MAX_INPUT_CHARS`: тогда берётся максимальный цельный префикс блоков в исходном
порядке, помещающийся в лимит длины сериализованного пользовательского сообщения.
Без этой настройки блоки не отбираются. Возвращает `BaselineResult`:
прогноз отдельно от `submitted_blocks`. В CLI переданные блоки сохраняются отдельным
событием `baseline_input` в `logs/baseline-*.trace.jsonl`; ответ в JSONL остаётся по
схеме прогноза. `src.baseline.baseline(...)` — адаптер, возвращающий только прогноз.
На обеих границах ошибки клиента и ошибки формата ответа не маскируются.

Для локальной проверки без API-ключа используйте подставной клиент в тестах:

```bash
python -m unittest discover -s tests -v
```
