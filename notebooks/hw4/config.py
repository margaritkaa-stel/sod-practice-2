"""Настройки графика для очищенного снимка Palmer Penguins из ДЗ № 3."""

CSV_PATH = "data/penguins_clean.csv"

# Год в CSV хранится числом. При загрузке Flask преобразует значения фильтра в строки.
X_COLUMN = "species"
Y_COLUMN = "body_mass_g"
FILTER_COLUMN = "year"
FILTER_OPTIONS = {
    "all": "Все годы",
    "2007": "2007 год",
    "2008": "2008 год",
    "2009": "2009 год",
}
DEFAULT_FILTER = "all"

CHART_TYPE = "bar"
AGGREGATION = "median"
X_IS_DATE = False

PAGE_TITLE = "Масса тела пингвинов архипелага Палмер"
PAGE_SUBTITLE = "Медианная масса по видам и годам · 342 наблюдения за 2007–2009 годы"
FILTER_LABEL = "Год наблюдения"
X_LABEL = "Вид пингвина"
Y_LABEL = "Медианная масса тела, г"
SOURCE_NOTE = "Источник — Palmer Penguins, Horst, Hill и Gorman (2020). В расчётах учтены наблюдения с известной массой тела."
