# Лабораторна робота №5
# Варіант 2

Оренда житла: оголошення. `x`: площа, м²; `y`: місячна орендна плата, грн.
Відбір: `y >= 20000`.

## Встановлення

```
pip install -r requirements.txt
```

## Запуск

Команди виконуються з кореня репозиторію.

```
python -m labs.lab05.main --input-dir labs/lab05/data/variant_02 --output-dir labs/lab05/results/run_02
```

Каталог результатів має бути новим або порожнім.
Комплект результатів збережено в `labs/lab05/results/run_01`.

## Вихідні файли

`clean.csv`: чисті рядки без дублікатів.

`rejected.csv`: відхилені рядки з колонкою `reason`.

`group_summary.csv`: зведення по групах (`rows`, `known_y`, `missing_y`, `mean_y`, `median_y`, `above_count`).

`summary.json`: варіант, поріг, показники якості, середнє та стандартне відхилення `y`, кореляція Пірсона.

Статуси кореляції: `ok`, `insufficient_data`, `constant_input`.

## Перевірка

```
python -m pytest labs/lab05/tests -q

ruff check labs/lab05

ruff format --check labs/lab05
```

Детальний вивід тестів: `python -m pytest labs/lab05/tests -v`