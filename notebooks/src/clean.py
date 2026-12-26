"""Очистка фиксированного снимка Palmer Penguins для анализа массы тела."""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/raw/penguins_20261215T161045_546178Z.csv"
OUTPUT = ROOT / "data/processed"
MEASUREMENTS = ["bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g"]
CATEGORIES = {
    "species": {"Adelie", "Chinstrap", "Gentoo"},
    "island": {"Biscoe", "Dream", "Torgersen"},
    "sex": {"female", "male"},
}
COLUMNS = ["species", "island", *MEASUREMENTS, "sex", "year"]


def log_step(journal, field, rule, reason, before, after, loss):
    journal.append({
        "field": field, "rule": rule, "reason": reason,
        "rows_before": before, "rows_after": after,
        "rows_removed": before - after, "possible_loss": loss,
    })


def diagnose(raw):
    """Фиксирует пропуски, полные повторы и повторяемость возможного сочетания полей."""
    return {
        "raw_rows": len(raw),
        "raw_missing_by_column": {k: int(v) for k, v in raw.isna().sum().items()},
        "raw_exact_duplicates": int(raw.duplicated().sum()),
        "repeated_species_island_year_sex": int(
            raw.duplicated(["species", "island", "year", "sex"]).sum()
        ),
    }


def inspect_exact_duplicates(df, journal):
    # Даже полное совпадение может описывать две разные особи без ID.
    # Поэтому сохраняем записи, фиксируя обнаруженные полные совпадения.
    count = int(df.duplicated().sum())
    log_step(journal, "Все исходные поля", f"Полных совпадений: {count}; строки сохранены",
             "Без идентификатора нельзя доказать повтор одной особи.",
             len(df), len(df), "Нет; при совпадении возможен повтор измерения.")
    return df.copy()


def convert_types(df, journal):
    out = df.copy()
    for col in MEASUREMENTS:
        out[col] = pd.to_numeric(out[col], errors="raise").astype("Float64")
    out["year"] = pd.to_numeric(out["year"], errors="raise").astype("Int64")
    for col in CATEGORIES:
        out[col] = out[col].str.strip().astype("string")
    log_step(journal, "Измерения, год, категории", "Числа Float64, год Int64, категории string",
             "Год имеет точность до года; измерения сохраняют пропуски.",
             len(df), len(out), "Нет; ошибки преобразования останавливают запуск.")
    return out


def check_domain(df, journal):
    """Останавливает обработку при выходе за допустимую предметную область."""
    for col, allowed in CATEGORIES.items():
        assert df[col].dropna().isin(allowed).all(), f"Неизвестная категория: {col}"
    assert df["year"].notna().all(), "Неизвестен год наблюдения"
    assert df["year"].between(2007, 2009).all(), "Год вне периода снимка"
    for col in MEASUREMENTS:
        known = df[col].dropna()
        assert (known.gt(0) & known.lt(float("inf"))).all(), f"Невозможное измерение: {col}"
    log_step(journal, "Измерения, категории, год", "Известные числа конечны и > 0; категории и годы допустимы",
             "Проверка предметных ограничений до исключения пропусков.", len(df), len(df),
             "Нет; при нарушении требуется исследование исходной записи.")
    return df.copy()


def handle_missing(df, journal):
    critical = ["species", "body_mass_g"]
    out = df.dropna(subset=critical).copy()
    log_step(journal, "species, body_mass_g", "Исключены строки с неизвестным видом или массой",
             "Медиана массы по видам требует обоих полей.", len(df), len(out),
             "Могут быть исключены особи с систематически отсутствующим измерением.")
    log_step(journal, "sex, island и остальные измерения", "Пропуски сохранены",
             "Эти поля не обязательны для исследовательского вопроса.", len(out), len(out),
             "Нет; анализ дополнительных характеристик потребует учёта пропусков.")
    return out


def flag_mass_outliers(df, journal):
    out = df.copy()
    groups = out.groupby("species")["body_mass_g"]
    q1 = groups.transform(lambda values: values.quantile(0.25))
    q3 = groups.transform(lambda values: values.quantile(0.75))
    iqr = q3 - q1
    out["mass_outlier_iqr"] = (
        (out["body_mass_g"] < q1 - 1.5 * iqr)
        | (out["body_mass_g"] > q3 + 1.5 * iqr)
    ).astype(bool)
    count = int(out["mass_outlier_iqr"].sum())
    log_step(journal, "body_mass_g", f"Межквартильный флаг по видам; отмечено {count}",
             "Различия массы между видами естественны, редкие значения могут быть реальными.",
             len(df), len(out), "Нет; флаг используется только для дополнительной диагностики.")
    return out


def validate(df, journal, raw_rows):
    assert not df.empty, "Пустой результат"
    assert df[["species", "body_mass_g"]].notna().all().all(), "Пропуски критических полей"
    assert df["species"].isin(CATEGORIES["species"]).all(), "Неизвестный вид"
    assert set(df["species"]) == CATEGORIES["species"], "Отсутствует один из трёх видов"
    assert df["body_mass_g"].gt(0).all(), "Масса должна быть положительной"
    assert len(df) / raw_rows >= 0.95, "Сохранено менее 95% наблюдений"
    assert df["mass_outlier_iqr"].notna().all(), "Есть неопределённые флаги выбросов"
    log_step(journal, "Результат", "Проверены критические поля, три вида, масса, флаги и доля сохранения",
             "Вход пригоден для сравнения медианной массы.", len(df), len(df), "Нет.")
    return df


def run_pipeline(raw):
    assert list(raw.columns) == COLUMNS, "Неожиданная структура CSV"
    assert len(raw) > 0, "Пустой сырой снимок"
    journal = []
    clean = (
        raw.pipe(inspect_exact_duplicates, journal)
        .pipe(convert_types, journal)
        .pipe(check_domain, journal)
        .pipe(handle_missing, journal)
        .pipe(flag_mass_outliers, journal)
        .pipe(validate, journal, len(raw))
    )
    return clean, pd.DataFrame(journal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT,
                        help="Путь к полному сырому CSV")
    args = parser.parse_args()
    source = args.input
    raw_content = source.read_bytes()
    raw = pd.read_csv(BytesIO(raw_content), dtype="string")
    report = diagnose(raw)
    clean, journal = run_pipeline(raw)
    report.update({
        "source_file": source.name,
        "source_sha256": hashlib.sha256(raw_content).hexdigest(),
        "clean_rows": len(clean),
        "rows_removed": len(raw) - len(clean),
        "retained_pct": round(100 * len(clean) / len(raw), 3),
        "clean_missing_by_column": {k: int(v) for k, v in clean.isna().sum().items()},
        "rows_by_species": {k: int(v) for k, v in clean.groupby("species").size().items()},
        "mass_outliers_by_species": {
            k: int(v) for k, v in clean.groupby("species")["mass_outlier_iqr"].sum().items()
        },
        "checks_passed": True,
    })
    OUTPUT.mkdir(parents=True, exist_ok=True)
    clean.to_csv(OUTPUT / "penguins_clean.csv", index=False, na_rep="NA")
    journal.to_csv(OUTPUT / "cleaning_journal.csv", index=False)
    (OUTPUT / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Строк до: {len(raw)}; после: {len(clean)}")
    print(f"Сохранено: {report['retained_pct']}%")
    print(f"Отмечено выбросов: {int(clean['mass_outlier_iqr'].sum())}")
    print("Все проверки пройдены. Результаты: data/processed/")


if __name__ == "__main__":
    main()
