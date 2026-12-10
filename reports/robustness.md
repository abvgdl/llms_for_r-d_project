# Проверка устойчивости агента SciAudit

## Выбор утверждений до запуска вариантов

В выборку вошли исходные записи с валидным ответом агента и итоговой разметкой. Квоты по статьям зафиксированы как 3 / 3 / 2. Сначала включены два случая расхождения вердикта с эталоном. Остальные утверждения подобраны для проверки разных типов доказательств, включая статистику корпуса, численные сравнения в таблицах и ограничение эксперимента. Выборка намеренно включает ошибки и служит для диагностики устойчивости на этих восьми примерах.

| Статья | Исходный ID | Критерий включения |
|---|---|---|
| № 50 | `sciaudit_p50_01` | Сравнение способов оценки на одной и той же четвёрке моделей |
| № 50 | `sciaudit_p50_04` | Ошибка вердикта и пропуск двух строк таблицы с отдельными бенчмарками |
| № 50 | `sciaudit_p50_06` | Ограничение основного эксперимента и отдельная проверка на ARC-Challenge |
| LoCoMo | `locomo_01` | Описательная статистика корпуса в трёх единицах |
| LoCoMo | `locomo_03` | Две метрики в одной таблице меняются в противоположных направлениях |
| LoCoMo | `locomo_05` | Сравнение recall@k при двух значениях k |
| HCM | `hcm_01` | Ошибка вердикта и пропуск строки AVG таблицы 2 |
| HCM | `hcm_06` | Сравнение задержки со значением и диапазоном в мс на изображение |

## Оригиналы и перефразирования

Участник `student_03` сверил оригиналы и подтвердил смысловую эквивалентность всех восьми перефразирований. Подтверждение зафиксировано в манифесте для записей `claim_paraphrase`.

| Исходный ID | Оригинал | Перефразирование |
|---|---|---|
| `sciaudit_p50_01` | On ARC-Challenge, the mean pairwise Spearman correlation of model rankings across prompt templates rose from 0.3036 with heuristic scoring to 0.9187 with LLM-as-a-Judge when both methods were evaluated on the same four open-source models. | When both scoring methods were evaluated on the same four open-source models on ARC-Challenge, the mean pairwise Spearman correlation of model rankings across prompt templates was 0.3036 for heuristic scoring and increased to 0.9187 for LLM-as-a-Judge. |
| `sciaudit_p50_04` | For the human-annotated sample, Fleiss' kappa for agreement in answer correctness across the 12 prompt templates was above 0.6 on each of the six benchmarks. | In the human-annotated sample, agreement on answer correctness across the 12 prompt templates exceeded 0.6 as measured by Fleiss' kappa for each of the six benchmarks. |
| `sciaudit_p50_06` | Computational constraints limited the main evaluation to 12 prompt templates per benchmark. In a separate ARC-Challenge comparison, the authors reported similar ranking consistency and variance metrics with 12 templates and with more than 100 prompts. | Because of computational constraints, the main evaluation used only 12 prompt templates for each benchmark. The authors reported that a separate comparison on ARC-Challenge yielded similar ranking consistency and variance metrics for 12 templates and for more than 100 prompts. |
| `locomo_01` | LoCoMo conversations average 588.2 turns, 27.2 sessions, and 16,618.1 tokens. | The mean conversation length in LoCoMo is 588.2 turns, 27.2 sessions, and 16,618.1 tokens. |
| `locomo_03` | For GPT-3.5 Turbo, raising the context window from 4K to 16K increases overall question-answering F1 from 23.9 to 35.9, while adversarial-question F1 falls from 34.8 to 14.8. | When the context window for GPT-3.5 Turbo grows from 4K to 16K, overall question-answering F1 rises from 23.9 to 35.9, whereas F1 on adversarial questions drops from 34.8 to 14.8. |
| `locomo_05` | For GPT-3.5 Turbo with Dialog retrieval, increasing k from 5 to 25 raises overall recall@k from 56.7 to 76.7. | With Dialog retrieval for GPT-3.5 Turbo, overall recall@k rises from 56.7 to 76.7 when k is increased from 5 to 25. |
| `hcm_01` | В эксперименте по обнаружению данных вне обучающего распределения на CIFAR‑10 добавление mixup к HCM повысило средний AUROC с 85,04% до 89,44%. | В эксперименте на CIFAR‑10 по обнаружению данных вне обучающего распределения средний AUROC HCM после добавления mixup вырос с 85,04% до 89,44%. |
| `hcm_06` | В тесте вычислительной эффективности на CIFAR‑10 задержка HCM составила 0,19 мс на изображение, а у ансамбля из пяти моделей — 0,25–0,38 мс. | В тесте вычислительной эффективности на CIFAR‑10 HCM обрабатывал одно изображение с задержкой 0,19 мс, тогда как задержка ансамбля из пяти моделей составляла 0,25–0,38 мс на изображение. |

## Проверка входов и конфигурации

- Проверены 8 оригиналов, 16 уникальных входов и 16 строк манифеста. Каждый исходный ID встречается ровно один раз для каждого типа преобразования. У исходных ответов и итоговой разметки проверены схемы и ссылки на блоки.
- Восемь копий статей лежат в `data/robustness/papers/`. В каждой копии одиночные обычные пробелы между непробельными символами удвоены в поле `blocks[].text` по шаблону `(?<=\S) (?=\S)`. Существующие переносы строк, значения и разделители таблиц сохранены. После загрузки изменились 205 из 208 блоков каждой копии статьи № 50, 151 из 153 блоков каждой копии LoCoMo и 217 из 224 блоков каждой копии HCM. Нормализованный по пробелам текст каждого блока совпал с оригиналом. `paper_id`, порядок блоков, `bid` и прочие поля совпали целиком.
- В текущем коммите `d804752` файлы `run.py`, `src/`, `schemas/` и `scripts/score.py` совпадают с коммитом `2ee63bf`. Текущий Okapi BM25 с `k=5`, `k1=1.2`, `b=0.75` воспроизвёл порядок кандидатов из `logs/agent-resume-ihy3pvid/agent-agent_raw.trace.jsonl` для всех 18 оригиналов. Все 18 финальных ответов в этом журнале совпали с `agent_raw.jsonl`. Для всех восьми вариантов `article_format` порядок кандидатов сохранился, а у каждого варианта изменилось содержимое хотя бы одного блока, передаваемого модели.
- Для исходных ответов пользователь подтвердил `LLM_MODEL=claude-sonnet-5-5`. В переписке о предыдущем запуске указан провайдер `https://api.voidluv.com/v1` и тайм-аут 240 секунд для возобновлённого прогона. Локальный запуск в режиме `agent` сохранил 16 ответов в `data/robustness/predictions.jsonl`. Все ответы прошли проверку схемы и ссылок и совпали с финальными записями трассировки. Трассировка, черновики и журнал ошибок сохранены в `logs/robustness/`. Журнал ошибок пуст.
- После подготовки данных прошёл 31 тест проекта. Контрольные суммы `agent_raw.jsonl` и `final_annotations.jsonl` сохранились.

## Источники копий статей

Копии в `data/robustness/papers/` подготовлены из машиночитаемых версий статей. Текст блоков преобразован из PDF, затем в копиях изменены пробелы. Для источников указана лицензия [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

- Andong Hua, Kenan Tang, Chenhe Gu, Jindong Gu, Eric Wong, Yao Qin. *Flaw or Artifact? Rethinking Prompt Sensitivity in Evaluating LLMs*. [Публикация](https://aclanthology.org/2025.emnlp-main.1006/) · [Условия ACL Anthology](https://aclanthology.org/faq/copyright/)
- Adyasha Maharana, Dong-Ho Lee, Sergey Tulyakov, Mohit Bansal, Francesco Barbieri, Yuwei Fang. *Evaluating Very Long-Term Conversational Memory of LLM Agents*. [Публикация](https://aclanthology.org/2024.acl-long.747/) · [Условия ACL Anthology](https://aclanthology.org/faq/copyright/)
- Eunseo Choi, Ho-Yeon Kim, Jaewon Lee, Taeyong Jo, Myungjun Lee, Heejin Ahn. *Uncertainty Estimation via Hyperspherical Confidence Mapping*. [Публикация и лицензия](https://arxiv.org/abs/2605.05964)

## Метрики

Результаты `scripts/score.py` рассчитаны по парам из манифеста. Вердикты сравнены с итоговой разметкой исходных ID, ссылки — как множества `bid`.

| Преобразование | Валидные пары | Совпадение вердиктов | Полное совпадение множеств bid | Точность оригиналов | Точность вариантов |
|---|---:|---:|---:|---:|---:|
| `claim_paraphrase` | 8/8 | 7/8 | 5/8 | 6/8 | 6/8 |
| `article_format` | 8/8 | 8/8 | 8/8 | 6/8 | 6/8 |

Покрытие составило **16/16**. В этой выборке удвоение одиночных пробелов сохранило все вердикты и множества ссылок. Перефразирование изменило один вердикт и три множества ссылок. Точность осталась 6/8 для обоих преобразований. Две исходные ошибки сохранились во всех вариантах.

## Разбор случаев

Тексты оригиналов и перефразирований приведены выше. В вариантах `article_format` текст утверждения совпадает с оригиналом.

| Вход | Кандидаты BM25 по порядку | Вердикт агента | Ссылки агента |
|---|---|---|---|
| `sciaudit_p50_04` | `b075 b077 b078 b079 b080` | `overclaimed` | `b075 b077 b078 b079 b080` |
| `sciaudit_p50_04__claim_paraphrase` | `b081 b075 b077 b078 b079` | `overclaimed` | `b081 b075 b077 b078 b079` |
| `sciaudit_p50_04__article_format` | `b075 b077 b078 b079 b080` | `overclaimed` | `b075 b077 b078 b079 b080` |
| `hcm_01` | `b190 b059 b123 b199 b056` | `contradicted` | `b059 b199` |
| `hcm_01__claim_paraphrase` | `b190 b059 b123 b199 b056` | `insufficient` | `b059 b199` |
| `hcm_01__article_format` | `b190 b059 b123 b199 b056` | `contradicted` | `b059 b199` |

**`sciaudit_p50_04`.** Эталонный вердикт `warranted`. В шести строках таблицы 3 (`b074`–`b079`) значения Fleiss’ κ составляют от 0.6708 до 0.7881. Во всех трёх ответах агент поставил `overclaimed`. Оригинальный поиск и обе модификации пропустили ARC-Challenge (`b074`) и GPQA-Diamond (`b076`). В перефразировании среди кандидатов и ссылок `b080` с общим агрегатом заменился на `b081`, который подтверждает определение κ и использование 12 шаблонов. Для проверки порога по каждому бенчмарку нужны обе пропущенные строки.

**`hcm_01`.** Эталонный вердикт `warranted`. Строка AVG таблицы 2 в `b057` даёт 85,04% для HCM и 89,44% для HCM mix. Блок `b056` задаёт CIFAR-10 как ID-датасет, а `b059` связывает HCM mix с mixup и подтверждает 89,44%. Ключевой `b057` во всех трёх случаях остался вне пятёрки BM25. Агент каждый раз сослался на `b059` и дополнительную таблицу 8 (`b199`). Её AVG 90,30% нельзя интерпретировать как vanilla-базу из таблицы 2. После перефразирования вердикт изменился с `contradicted` на `insufficient`, хотя кандидаты и ссылки совпали. Изменение формулировки не исправило ошибку.

Ещё два перефразирования сохранили правильный вердикт `warranted` и добавили подходящие ссылки:

- **`locomo_01`.** К `b015` добавился `b109`, который подтверждает 27.2 сессии и 16,618.1 токена на разговор. Указанные там 21.6 реплики относятся к одной сессии. Среднее 588.2 реплики на разговор подтверждает таблица 1 в `b015`.
- **`locomo_05`.** К `b056` добавился `b047`. В обоих блоках строки Dialog содержат overall R@k 56.7 при k=5 и 76.7 при k=25. `b056` также содержит подпись таблицы с названием модели.

## Воспроизведение

Из корня репозитория проверьте подготовленные входы и пересчитайте метрики. Команда оценки поддерживает и пустой файл прогнозов.

```bash
python3 scripts/validate.py --kind input --path data/robustness/inputs.jsonl

python3 scripts/score.py \
  --gold data/submission/final_annotations.jsonl \
  --after data/submission/agent_raw.jsonl \
  --manifest data/robustness/manifest.jsonl \
  --variants data/robustness/predictions.jsonl
```

Для запуска задайте `LLM_API_KEY` в окружении. Команда ниже выставляет подтверждённую модель, URL провайдера и тайм-аут возобновлённого исходного прогона. Она запускает только отсутствующие ID. Каждый вызов сохраняет отдельные вход, промежуточные прогнозы и журналы в `logs/robustness-*`. После частичного сбоя валидные ответы сливаются с уже сохранёнными. Повтор той же команды отправляет только оставшиеся входы.

```bash
export LLM_MODEL=claude-sonnet-5-5
export LLM_BASE_URL=https://api.voidluv.com/v1
export LLM_TIMEOUT_SECONDS=240

python3 - <<'PY'
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

from scripts.score import read_predictions
from scripts.validate import read_inputs, related_records

for name in ('LLM_MODEL', 'LLM_BASE_URL', 'LLM_TIMEOUT_SECONDS', 'LLM_API_KEY'):
    if not os.environ.get(name):
        sys.exit(f'Missing environment variable: {name}')

directory = Path('data/robustness')
inputs, evidence = read_inputs(directory / 'inputs.jsonl')
predictions = directory / 'predictions.jsonl'
existing = read_predictions(predictions)
if existing.invalid or existing.unidentified_rows or existing.valid.keys() - inputs.keys():
    sys.exit('Resolve invalid or unexpected rows in predictions.jsonl before resuming.')

completed = related_records(predictions, 'prediction', evidence) if existing.valid else {}
pending = {key: row for key, row in inputs.items() if key not in completed}
if not pending:
    sys.exit(0)

def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
                    encoding='utf-8')

logs = Path(mkdtemp(prefix='robustness-', dir='logs'))
batch_input = logs / 'inputs.jsonl'
batch_output = logs / 'predictions.jsonl'
write_jsonl(batch_input, pending.values())
result = subprocess.run([
    sys.executable, 'run.py', '--method', 'agent',
    '--input', str(batch_input), '--output', str(batch_output), '--log-dir', str(logs),
])
if batch_output.exists() and batch_output.stat().st_size:
    incoming = related_records(batch_output, 'prediction', {key: evidence[key] for key in pending})
    completed.update(incoming)
    merged = logs / 'merged.jsonl'
    write_jsonl(merged, (completed[key] for key in inputs if key in completed))
    merged.replace(predictions)
print(f'{len(completed)}/{len(inputs)} valid predictions. Logs: {logs}')
sys.exit(result.returncode)
PY
```

После прогона проверьте ответы по вариантам и повторите расчёт метрик.

```bash
python3 scripts/validate.py --kind prediction \
  --path data/robustness/predictions.jsonl --inputs data/robustness/inputs.jsonl
```
