# Каталог Scraping Sandbox в SQLite

Проект собирает товары с учебного сайта [Scraping Sandbox](https://scrapingsandbox.com/infinite-scroll) через Playwright, очищает данные и сохраняет текущее состояние каждого товара в SQLite. В основной таблице каждому артикулу соответствует одна строка.

## Установка

Выполните команды из корня репозитория. Окружение проверено на macOS с Python 3.14.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.14.txt
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright"
python -m playwright install chromium --only-shell
```

## Сбор из терминала

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright"
python pipeline.py --limit 240
```

Допустимый размер выборки — от 200 до 500 карточек. По умолчанию конвейер загружает 240 товаров, чтобы оставить запас на очистку. Playwright прокручивает каталог и читает поля с отдельных страниц товара. После очистки партия должна содержать хотя бы 200 уникальных артикулов.

## Jupyter Notebook

В активированном окружении установите ядро и инструмент запуска из терминала.

```bash
python -m pip install ipykernel==7.4.0 nbclient==0.11.0
jupyter execute --timeout=1200 scraping_sandbox.ipynb
```

В Jupyter или VS Code откройте [scraping_sandbox.ipynb](scraping_sandbox.ipynb) из корня репозитория, выберите `.venv` как ядро Python и выполните все ячейки. По умолчанию ноутбук запускает конвейер на сайте и записывает данные во временную базу. Для просмотра включённой базы без интернета установите `RUN_LIVE = False`.

## Запуск Airflow

В активированном окружении из корня репозитория выполните команды ниже. Последняя команда запускает все три задачи один раз локально.

```bash
export AIRFLOW_HOME="$PWD/.airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export PYTHONPATH="$PWD"
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright"
airflow db migrate
airflow dags test scraping_sandbox --dagfile-path dags/scraping_sandbox.py
```

Для запуска планировщика и веб-интерфейса используйте `airflow standalone` из того же окружения. Откройте интерфейс на `localhost:8080` и включите DAG `scraping_sandbox`. Расписание — ежедневно в 03:00 UTC, или в 08:00 по Алматы. У задач настроены две повторные попытки с паузой в две минуты. Airflow пропускает пропущенные даты и выполняет один запуск одновременно.

## Результат

База находится в `data/products.sqlite3`. Схема описана в [schema.sql](schema.sql). Цены хранятся в центах, отсутствие цены сравнения и скидки — в `NULL`. Процент скидки вычисляется из цен с округлением до целого. Повторная загрузка обновляет товары по артикулу. Служебная база Airflow находится отдельно в `.airflow/`.

```bash
sqlite3 data/products.sqlite3 \
  'SELECT COUNT(*) AS rows, COUNT(DISTINCT sku) AS unique_skus FROM products;'
python -m unittest discover -s tests
```

## Материалы

- [Отчёт на английском в PDF](docs/report.pdf)
- [Презентация на английском в PowerPoint](docs/presentation.pptx)
- [Лог проверочного запуска Airflow](docs/airflow-run.txt)
