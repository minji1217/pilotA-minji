"""
Pilot A - loader_flood.py

풍수해(호우·태풍) 엑셀 3개를 읽어, 지진 loader.py와 똑같은 모양의
PilotABatch / EvalGroundTruthBatch를 만든다.
모델 코드(regression / likelihood / prior / marginal / infer / eval)는 손대지 않는다.

읽는 파일 (지진 파일 3개와 1:1로 짝을 맞춘 것):
    풍수해_시군구별_통계데이터.xlsx      ← 재난프로젝트_시정촌별_통계데이터.xlsx
    풍수해_시군구별_prior재료_강우.xlsx   ← 재난프로젝트_시정촌별_USGS.xlsx
    풍수해_LS_FL_GT.xlsx                 ← LS_LF 데이터자료.xlsx

모델의 자리와 풍수해 자료의 대응:

    PilotABatch 필드     지진                     풍수해
    ------------------  -----------------------  ---------------------------------
    y[:, 0]             사망                     사망 + 실종
    y[:, 1]             중상                     부상
    y[:, 2]             경상                     이재민 (명)
    y[:, 3]             전파                     전파
    y[:, 4]             반파                     반파
    y[:, 5]             일부파손                 침수
    E[:, 0:3]           population               population
    E[:, 3:6]           households_general       households_general (설정으로 바꿀 수 있음)
    pgv                 PGV                      강우량 (기간 합계 또는 하루 최대)
    pi_ls               LS_prior(평균)           LS_prior
    pi_lq               LQ_prior(평균)           FL_prior  ← 두 번째 상태 자리에 침수(FL)를 넣는다
    event_idx           EVENTS 순서              FLOOD_EVENTS 순서

주의:
1. 필드 이름(pgv, pi_lq, gt_lq)은 지진 때 이름 그대로다. 풍수해에서는
   pgv=강우량, pi_lq=침수 prior, gt_lq=침수 정답으로 읽으면 된다.
2. LS_prior / FL_prior 칸이 비어 있으면 모델 입력을 만들 수 없다.
   모양만 점검하고 싶을 때는 placeholder_prior를 주면 빈 prior를 그 숫자로 채운다.
   이렇게 만든 batch로 낸 결과는 의미가 없다. 코드가 도는지 확인하는 용도다.
3. 아직 정하지 않은 선택(강우량 종류, 주택 채널의 노출량, 침수 정답의 NA 처리)은
   전부 FloodConfig에 모아 두었다. 여기 적힌 기본값은 결정이 아니라 임시값이다.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import torch

from schema import (
    DTYPE,
    INDEX_DTYPE,
    NUM_CHANNELS,
    NUM_EVENTS,
    EvalGroundTruthBatch,
    PilotABatch,
)


# ============================================================
# 1. 풍수해용 이름표
# ============================================================

# 이벤트 시트 순서. event_idx 0이 regression.py의 기준 이벤트(alpha_e=0)가 된다.
# 이벤트를 늘릴 때는 뒤에 덧붙인다. schema.NUM_EVENTS(=9)를 넘기면 안 된다.
FLOOD_EVENTS: tuple[str, ...] = (
    "2020 장마",
)

# 피해 6채널. y / E / obs_mask의 두 번째 차원이 이 순서다.
# 값은 통계 엑셀에서 더할 컬럼들이다. (사망·실종만 두 컬럼의 합)
FLOOD_CHANNELS: tuple[str, ...] = (
    "dead_missing",
    "injured",
    "displaced",
    "full_collapse",
    "half_collapse",
    "flooded",
)

FLOOD_DAMAGE_COLUMNS: dict[str, tuple[str, ...]] = {
    "dead_missing": ("사망", "실종"),
    "injured": ("부상",),
    "displaced": ("이재민",),
    "full_collapse": ("전파",),
    "half_collapse": ("반파",),
    "flooded": ("침수",),
}

# 사람 수를 세는 채널과 집 수를 세는 채널
PERSON_CHANNELS: frozenset[str] = frozenset({"dead_missing", "injured", "displaced"})

CODE_COLUMN: str = "시군구코드"
CODE_WIDTH: int = 5
POPULATION_COLUMN: str = "population"

LS_PRIOR_COLUMN: str = "LS_prior"
FL_PRIOR_COLUMN: str = "FL_prior"

GT_CODE_COLUMN: str = "sgg_code"
GT_LS_FLAG_COLUMN: str = "ls_flag"
GT_FL_FLAG_COLUMN: str = "fl_flag"

# 통계 시트의 note 컬럼. 피해 엑셀에 줄이 없어 0으로 채운 시군구에는 이 글로 시작하는 메모가 있다.
NOTE_COLUMN: str = "note"
NO_REPORT_NOTE_PREFIX: str = "피해 엑셀에 줄이 없어"

MISSING_MARKS: tuple[str, ...] = ("", "-", "–", "—")
NA_TEXTS: tuple[str, ...] = ("", "NA", "NaN", "nan", "N/A")

assert len(FLOOD_CHANNELS) == NUM_CHANNELS, "풍수해 채널 수는 모델의 채널 수와 같아야 한다."
assert len(FLOOD_EVENTS) <= NUM_EVENTS, "이벤트 수가 schema.NUM_EVENTS를 넘었다."


# ============================================================
# 2. 아직 정하지 않은 선택을 모아 둔 설정
# ============================================================

@dataclass(frozen=True)
class FloodConfig:
    """
    풍수해 loader의 선택지. 기본값은 결정이 아니라 임시값이다.

    intensity_column
        pgv 자리에 넣을 강우량 컬럼.
        "rain_total(mm)" = 이벤트 기간 합계, "rain_dmax(mm)" = 하루 최대.

    housing_exposure_column
        전파·반파·침수 채널의 노출량 컬럼.
        "households_general" = 이벤트가 난 달의 세대 수 (지진 때와 같은 칸),
        "housing_units_2023" = 2023년 말 주택 수.

    placeholder_prior
        None이면 prior가 빈 행을 모델에서 뺀다 (전부 비어 있으면 오류).
        숫자(예: 0.5)를 주면 빈 prior를 그 값으로 채운다. 모양 점검 전용이다.

    fl_na_as_zero
        침수 정답 fl_flag의 NA(침수흔적도에 기록 없음)를 어떻게 볼지.
        False = "모름"으로 두고 평가에서 뺀다 (지진 lq_flag와 같은 규칙).
        True  = "안 잠김(0)"으로 본다.

    mask_channels
        모델이 보지 않게 가릴 피해 채널 이름들. 가린 채널은 모든 행에서 obs_mask=False가 된다.
        예: ("flooded",) = 주택 침수 채널을 가린다.
        주택 침수는 FL(침수)을 거의 직접 알려 주는 칸이라, 넣은 결과와 가린 결과를 비교하려고 둔 선택지다.
        주의: 채널 하나를 전부 가리면 regression.py의 initialize_from_batch()가
        "Exposure 합은 모든 채널에서 0보다 커야 합니다"로 멈춘다. 학습까지 하려면 그쪽 확인이 필요하다.

    no_report_as_missing
        피해 엑셀에 줄이 없어 0으로 채운 시군구(note 컬럼에 표시)를 어떻게 볼지.
        False = 피해 0건으로 본다 (정부 공식 집계 기준).
        True  = "모름"으로 본다. 그 행의 피해 6채널이 모두 obs_mask=False가 된다.
    """

    intensity_column: str = "rain_total(mm)"
    housing_exposure_column: str = "households_general"
    placeholder_prior: float | None = None
    fl_na_as_zero: bool = False
    mask_channels: tuple[str, ...] = ()
    no_report_as_missing: bool = False

    def __post_init__(self) -> None:
        unknown = [c for c in self.mask_channels if c not in FLOOD_CHANNELS]
        if unknown:
            raise ValueError(f"mask_channels에 없는 채널 이름이 있습니다: {unknown}. 쓸 수 있는 이름: {FLOOD_CHANNELS}")
        if self.placeholder_prior is not None and not 0.0 <= self.placeholder_prior <= 1.0:
            raise ValueError("placeholder_prior는 0~1 사이여야 합니다.")


# ============================================================
# 3. 엑셀 읽기 공통
# ============================================================

def _normalize_code(value: object) -> str | None:
    """시군구코드를 5자리 문자열로 맞춘다. 11110, 11110.0, "11110" → "11110"."""
    if pd.isna(value):
        return None

    text = str(value).strip()
    if not text:
        return None

    numeric = pd.to_numeric(text, errors="coerce")
    if pd.isna(numeric) or not float(numeric).is_integer():
        return None

    code = str(int(float(numeric))).zfill(CODE_WIDTH)
    if len(code) != CODE_WIDTH:
        raise ValueError(f"시군구코드는 {CODE_WIDTH}자리여야 합니다: {value!r}")

    return code


def _read_table(path: str | Path, sheet_name: str, code_column: str) -> pd.DataFrame:
    """
    제목·설명 줄을 건너뛰고 실제 표만 읽은 뒤, 코드가 있는 행만 남긴다.

    헤더 행은 code_column 이름이 들어 있는 첫 행으로 찾는다.
    코드 컬럼은 CODE_COLUMN("시군구코드")이라는 이름의 5자리 문자열로 통일한다.
    """
    with pd.ExcelFile(path) as xls:
        if sheet_name not in xls.sheet_names:
            raise ValueError(
                f"시트를 찾을 수 없습니다: '{sheet_name}' (파일: {Path(path).name}, "
                f"있는 시트: {xls.sheet_names})"
            )
        raw = pd.read_excel(xls, sheet_name=sheet_name, header=None)

    header_row = None
    for row_idx, row in raw.iterrows():
        values = {str(value).strip() for value in row.tolist() if pd.notna(value)}
        if code_column in values:
            header_row = int(row_idx)
            break

    if header_row is None:
        raise ValueError(f"[{sheet_name}] '{code_column}' 컬럼이 있는 헤더 행을 찾지 못했습니다.")

    df = raw.iloc[header_row + 1:].copy()
    df.columns = [str(c).strip() if pd.notna(c) else f"_empty_{i}" for i, c in enumerate(raw.iloc[header_row])]
    df = df.dropna(axis=0, how="all")

    codes = df[code_column].map(_normalize_code)
    df = df.loc[codes.notna()].copy()
    df[CODE_COLUMN] = codes.loc[codes.notna()].astype(str)

    if df[CODE_COLUMN].duplicated().any():
        duplicates = df.loc[df[CODE_COLUMN].duplicated(keep=False), CODE_COLUMN].tolist()
        raise ValueError(f"[{sheet_name}] 중복 시군구코드가 있습니다: {duplicates}")

    return df.reset_index(drop=True)


def _require_columns(df: pd.DataFrame, columns: tuple[str, ...], *, sheet_name: str, source: str) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"[{sheet_name}] {source} 필수 컬럼이 없습니다: {missing}")


def _parse_count(series: pd.Series, *, sheet_name: str, column_name: str) -> tuple[pd.Series, pd.Series]:
    """
    피해 컬럼 하나를 (숫자, 관측 여부)로 나눈다.

    빈칸과 '-'는 0건이 아니라 결측이다. 숫자 자리에는 0을 넣고 관측 여부를 False로 둔다.
    """
    stripped = series.astype("string").str.strip()
    missing = series.isna() | stripped.isin(MISSING_MARKS)
    numeric = pd.to_numeric(series.where(~missing), errors="coerce")

    invalid = (~missing) & numeric.isna()
    if invalid.any():
        bad = series.loc[invalid].astype(str).unique().tolist()
        raise ValueError(f"[{sheet_name}] '{column_name}'에 숫자도 결측 표시도 아닌 값이 있습니다: {bad}")

    return numeric.fillna(0.0).astype("float64"), (~missing).astype(bool)


# ============================================================
# 4. 시트별 정리
# ============================================================

def _prepare_stats_sheet(path: str | Path, event: str, config: FloodConfig) -> pd.DataFrame:
    """통계 시트 → 시군구코드, 피해 6채널, obs_* 6개, 노출량 2개."""
    df = _read_table(path, event, CODE_COLUMN)

    damage_columns = tuple(c for cols in FLOOD_DAMAGE_COLUMNS.values() for c in cols)
    _require_columns(
        df,
        (*damage_columns, POPULATION_COLUMN, config.housing_exposure_column),
        sheet_name=event,
        source="통계",
    )

    result = pd.DataFrame({CODE_COLUMN: df[CODE_COLUMN]})

    # 피해 엑셀에 줄이 없어 0으로 채운 시군구. 통계 엑셀의 note 컬럼으로 알아본다.
    if NOTE_COLUMN in df.columns:
        no_report = df[NOTE_COLUMN].astype("string").str.strip().str.startswith(NO_REPORT_NOTE_PREFIX).fillna(False).astype(bool)
    elif config.no_report_as_missing:
        raise ValueError(f"[{event}] no_report_as_missing=True인데 통계 시트에 '{NOTE_COLUMN}' 컬럼이 없습니다.")
    else:
        no_report = pd.Series(False, index=df.index)
    result["no_report"] = no_report

    for channel in FLOOD_CHANNELS:
        total = pd.Series(0.0, index=df.index)
        observed = pd.Series(True, index=df.index)

        # 사망·실종처럼 두 컬럼을 더하는 채널은 둘 다 있어야 관측된 것으로 본다.
        for column in FLOOD_DAMAGE_COLUMNS[channel]:
            values, column_observed = _parse_count(df[column], sheet_name=event, column_name=column)
            total = total + values
            observed = observed & column_observed

        if channel in config.mask_channels:
            observed = pd.Series(False, index=df.index)
        if config.no_report_as_missing:
            observed = observed & ~no_report

        result[channel] = total.where(observed, 0.0)
        result[f"obs_{channel}"] = observed

    result["E_person"] = pd.to_numeric(df[POPULATION_COLUMN], errors="coerce").astype("float64")
    result["E_housing"] = pd.to_numeric(df[config.housing_exposure_column], errors="coerce").astype("float64")

    return result


def _prepare_material_sheet(path: str | Path, event: str, config: FloodConfig) -> pd.DataFrame:
    """prior·강우 시트 → 시군구코드, pi_ls, pi_fl, intensity."""
    df = _read_table(path, event, CODE_COLUMN)
    _require_columns(
        df,
        (LS_PRIOR_COLUMN, FL_PRIOR_COLUMN, config.intensity_column),
        sheet_name=event,
        source="prior·강우",
    )

    result = pd.DataFrame({CODE_COLUMN: df[CODE_COLUMN]})
    result["pi_ls"] = pd.to_numeric(df[LS_PRIOR_COLUMN], errors="coerce").astype("float64")
    result["pi_fl"] = pd.to_numeric(df[FL_PRIOR_COLUMN], errors="coerce").astype("float64")
    result["intensity"] = pd.to_numeric(df[config.intensity_column], errors="coerce").astype("float64")

    for name in ("pi_ls", "pi_fl"):
        out_of_range = result[name].notna() & ((result[name] < 0) | (result[name] > 1))
        if out_of_range.any():
            bad = result.loc[out_of_range, CODE_COLUMN].tolist()
            raise ValueError(f"[{event}] {name}가 0~1 범위를 벗어났습니다: {bad}")

    return result


def _merge_event(
    stats_df: pd.DataFrame,
    material_df: pd.DataFrame,
    event: str,
    config: FloodConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    같은 이벤트의 통계와 prior·강우를 시군구코드로 잇는다.

    출력: (모델에 쓸 행, 빠진 행과 빠진 이유)
    """
    merged = stats_df.merge(
        material_df,
        on=CODE_COLUMN,
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    merged["prior_is_placeholder"] = False
    if config.placeholder_prior is not None:
        empty_prior = merged[["pi_ls", "pi_fl"]].isna().any(axis=1) & merged["_merge"].eq("both")
        merged.loc[empty_prior, "prior_is_placeholder"] = True
        merged[["pi_ls", "pi_fl"]] = merged[["pi_ls", "pi_fl"]].fillna(config.placeholder_prior)

    has_material_row = merged["_merge"].eq("both")
    has_prior = merged[["pi_ls", "pi_fl"]].notna().all(axis=1)
    has_intensity = merged["intensity"].notna()
    positive_intensity = merged["intensity"] > 0
    has_exposure = merged[["E_person", "E_housing"]].notna().all(axis=1)
    positive_exposure = (merged["E_person"] > 0) & (merged["E_housing"] > 0)

    usable = (
        has_material_row
        & has_prior
        & has_intensity
        & positive_intensity
        & has_exposure
        & positive_exposure
    )

    excluded = merged.loc[~usable].copy()
    excluded["exclude_reason"] = ""
    excluded.loc[~has_material_row, "exclude_reason"] += "prior·강우 행 없음; "
    excluded.loc[has_material_row & ~has_prior, "exclude_reason"] += "prior 결측; "
    excluded.loc[has_material_row & ~has_intensity, "exclude_reason"] += "강우량 결측; "
    excluded.loc[has_intensity & ~positive_intensity, "exclude_reason"] += "강우량 0 이하; "
    excluded.loc[~has_exposure, "exclude_reason"] += "노출량 결측; "
    excluded.loc[has_exposure & ~positive_exposure, "exclude_reason"] += "노출량 0 이하; "
    excluded["event"] = event

    model = merged.loc[usable].drop(columns="_merge").copy()
    model["event"] = event
    model["event_idx"] = FLOOD_EVENTS.index(event)

    return model.reset_index(drop=True), excluded.drop(columns="_merge").reset_index(drop=True)


def _load_all_events(
    stats_path: str | Path,
    material_path: str | Path,
    config: FloodConfig,
    events: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    for path, label in ((stats_path, "통계"), (material_path, "prior·강우")):
        if not Path(path).exists():
            raise FileNotFoundError(f"{label} XLSX를 찾을 수 없습니다: {path}")

    unknown = [event for event in events if event not in FLOOD_EVENTS]
    if unknown:
        raise ValueError(f"FLOOD_EVENTS에 없는 이벤트입니다: {unknown}")

    model_frames: list[pd.DataFrame] = []
    excluded_frames: list[pd.DataFrame] = []

    for event in events:
        stats_df = _prepare_stats_sheet(stats_path, event, config)
        material_df = _prepare_material_sheet(material_path, event, config)
        model_df, excluded_df = _merge_event(stats_df, material_df, event, config)

        if model_df.empty:
            reasons = excluded_df["exclude_reason"].value_counts().to_dict()
            raise ValueError(
                f"[{event}] 모델에 쓸 수 있는 행이 0개입니다. 빠진 이유: {reasons}\n"
                "LS_prior / FL_prior 칸이 아직 비어 있다면, 모양 점검용으로만 "
                "FloodConfig(placeholder_prior=0.5)를 줄 수 있습니다."
            )

        model_frames.append(model_df)
        excluded_frames.append(excluded_df)

    return (
        pd.concat(model_frames, ignore_index=True),
        pd.concat(excluded_frames, ignore_index=True),
    )


# ============================================================
# 5. 밖에서 부르는 함수: 모델 입력
# ============================================================

def load_flood_table(
    stats_path: str | Path,
    material_path: str | Path,
    config: FloodConfig = FloodConfig(),
    *,
    events: tuple[str, ...] = FLOOD_EVENTS,
) -> pd.DataFrame:
    """Tensor로 바꾸기 직전의 표를 돌려준다. 사람이 눈으로 확인하는 용도다."""
    model_df, _ = _load_all_events(stats_path, material_path, config, events)
    return model_df


def load_flood_excluded_rows(
    stats_path: str | Path,
    material_path: str | Path,
    config: FloodConfig = FloodConfig(),
    *,
    events: tuple[str, ...] = FLOOD_EVENTS,
) -> pd.DataFrame:
    """모델에서 빠진 시군구와 그 이유를 돌려준다."""
    _, excluded_df = _load_all_events(stats_path, material_path, config, events)
    return excluded_df


def load_flood_batch(
    stats_path: str | Path,
    material_path: str | Path,
    config: FloodConfig = FloodConfig(),
    *,
    events: tuple[str, ...] = FLOOD_EVENTS,
) -> PilotABatch:
    """
    풍수해 엑셀 2개를 읽어 PilotABatch를 만든다.

    지진의 load_pilot_a_batch()와 같은 자리에 쓰면 된다.
    """
    df = load_flood_table(stats_path, material_path, config, events=events)

    if df["prior_is_placeholder"].any():
        print(
            f"[경고] prior가 빈 {int(df['prior_is_placeholder'].sum())}행을 "
            f"placeholder {config.placeholder_prior}로 채웠습니다. "
            "이 batch는 모양 점검용이며, 여기서 나온 결과는 해석하면 안 됩니다."
        )

    y_columns = list(FLOOD_CHANNELS)
    mask_columns = [f"obs_{channel}" for channel in FLOOD_CHANNELS]
    exposure_columns = [
        "E_person" if channel in PERSON_CHANNELS else "E_housing"
        for channel in FLOOD_CHANNELS
    ]

    batch = PilotABatch(
        y=torch.tensor(df[y_columns].to_numpy(dtype="float64"), dtype=DTYPE),
        E=torch.tensor(df[exposure_columns].to_numpy(dtype="float64"), dtype=DTYPE),
        pgv=torch.tensor(df["intensity"].to_numpy(dtype="float64"), dtype=DTYPE),
        pi_ls=torch.tensor(df["pi_ls"].to_numpy(dtype="float64"), dtype=DTYPE),
        pi_lq=torch.tensor(df["pi_fl"].to_numpy(dtype="float64"), dtype=DTYPE),
        event_idx=torch.tensor(df["event_idx"].to_numpy(dtype="int64"), dtype=INDEX_DTYPE),
        obs_mask=torch.tensor(df[mask_columns].to_numpy(dtype=bool), dtype=torch.bool),
        municipality_code=tuple(df[CODE_COLUMN].astype(str).tolist()),
    )

    batch.validate()
    return batch


# ============================================================
# 6. 밖에서 부르는 함수: 정답(GT)
# ============================================================

def _parse_flag(series: pd.Series, *, sheet_name: str, column_name: str) -> pd.Series:
    """0 / 1 / NA만 허용하는 정답 칸을 숫자로 바꾼다. NA는 NaN으로 남는다."""
    numeric = pd.to_numeric(series, errors="coerce").astype("float64")
    text = series.astype("string").str.strip()

    invalid_text = numeric.isna() & ~(series.isna() | text.isin(NA_TEXTS))
    invalid_number = numeric.notna() & ~numeric.isin([0.0, 1.0])
    if invalid_text.any() or invalid_number.any():
        bad = series.loc[invalid_text | invalid_number].astype(str).unique().tolist()
        raise ValueError(f"[{sheet_name}] {column_name}는 0/1/NA만 허용합니다: {bad}")

    return numeric


def _prepare_gt_sheet(
    gt_path: str | Path,
    event: str,
    kind: str,
    flag_column: str,
) -> pd.DataFrame:
    """
    정답 시트 하나(LS 또는 FL)를 (시군구코드, flag)로 정리한다.

    시트가 비어 있으면(산림청 자료가 아직 없을 때) 빈 표를 돌려준다.
    그러면 그 종류의 정답은 전부 "모름"이 되어 평가에서 빠진다.
    """
    sheet_name = f"{event}({kind})"
    empty = pd.DataFrame({CODE_COLUMN: pd.Series(dtype=str), "flag": pd.Series(dtype="float64")})

    with pd.ExcelFile(gt_path) as xls:
        if sheet_name not in xls.sheet_names:
            return empty

    df = _read_table(gt_path, sheet_name, GT_CODE_COLUMN)
    if df.empty:
        return empty

    _require_columns(df, (flag_column,), sheet_name=sheet_name, source="GT")

    return pd.DataFrame({
        CODE_COLUMN: df[CODE_COLUMN],
        "flag": _parse_flag(df[flag_column], sheet_name=sheet_name, column_name=flag_column),
    })


def load_flood_ground_truth(
    gt_path: str | Path,
    model_batch: PilotABatch,
    config: FloodConfig = FloodConfig(),
) -> EvalGroundTruthBatch:
    """
    정답 엑셀을 model_batch의 행 순서에 맞춰 EvalGroundTruthBatch로 만든다.

    gt_lq 자리에 침수(FL) 정답이 들어간다.
    LS와 FL 중 하나라도 0/1로 확정된 행만 담는다.
    """
    if not Path(gt_path).exists():
        raise FileNotFoundError(f"GT XLSX를 찾을 수 없습니다: {gt_path}")

    model_batch.validate()

    aligned = pd.DataFrame({
        "model_row_idx": list(range(model_batch.batch_size)),
        "event_idx": model_batch.event_idx.detach().cpu().tolist(),
        CODE_COLUMN: list(model_batch.municipality_code),
    })
    aligned["ls"] = float("nan")
    aligned["fl"] = float("nan")

    for event_idx in sorted(aligned["event_idx"].unique()):
        event = FLOOD_EVENTS[event_idx]
        rows = aligned["event_idx"].eq(event_idx)

        for kind, column, target in (("LS", GT_LS_FLAG_COLUMN, "ls"), ("FL", GT_FL_FLAG_COLUMN, "fl")):
            sheet = _prepare_gt_sheet(gt_path, event, kind, column)
            lookup = dict(zip(sheet[CODE_COLUMN], sheet["flag"]))
            aligned.loc[rows, target] = aligned.loc[rows, CODE_COLUMN].map(lookup)

    aligned["ls_eval_mask"] = aligned["ls"].notna()
    if config.fl_na_as_zero:
        aligned["fl_eval_mask"] = True
    else:
        aligned["fl_eval_mask"] = aligned["fl"].notna()

    aligned = aligned.loc[aligned["ls_eval_mask"] | aligned["fl_eval_mask"]].reset_index(drop=True)
    if aligned.empty:
        raise ValueError("모델 행과 맞는 평가 가능한 정답이 없습니다.")

    def as_long(column: str) -> torch.Tensor:
        return torch.tensor(aligned[column].fillna(0).to_numpy(dtype="int64"), dtype=INDEX_DTYPE)

    def as_bool(column: str) -> torch.Tensor:
        return torch.tensor(aligned[column].to_numpy(dtype=bool), dtype=torch.bool)

    eval_batch = EvalGroundTruthBatch(
        model_row_idx=as_long("model_row_idx"),
        gt_ls=as_long("ls"),
        gt_lq=as_long("fl"),
        ls_eval_mask=as_bool("ls_eval_mask"),
        lq_eval_mask=as_bool("fl_eval_mask"),
        event_idx=as_long("event_idx"),
        municipality_code=tuple(aligned[CODE_COLUMN].astype(str).tolist()),
    )

    eval_batch.validate()
    return eval_batch


def load_flood_eval_inputs(
    stats_path: str | Path,
    material_path: str | Path,
    gt_path: str | Path,
    config: FloodConfig = FloodConfig(),
    *,
    events: tuple[str, ...] = FLOOD_EVENTS,
) -> tuple[PilotABatch, EvalGroundTruthBatch]:
    """모델 입력과 정답을 한 번에 만든다. 지진의 load_eval_inputs()와 같은 자리다."""
    batch = load_flood_batch(stats_path, material_path, config, events=events)
    return batch, load_flood_ground_truth(gt_path, batch, config)


# ============================================================
# 7. 점검용 요약
# ============================================================

def describe_batch(batch: PilotABatch, eval_gt: EvalGroundTruthBatch | None = None) -> str:
    """batch가 엑셀과 같은 숫자를 담았는지 눈으로 볼 수 있게 요약한다."""
    lines = [f"행 수: {batch.batch_size}"]

    for event_idx in sorted(set(batch.event_idx.tolist())):
        rows = batch.event_idx == event_idx
        lines.append(f"[{FLOOD_EVENTS[event_idx]}] {int(rows.sum())}행")

        for c, channel in enumerate(FLOOD_CHANNELS):
            observed = batch.obs_mask[rows, c]
            total = batch.y[rows, c][observed].sum().item()
            nonzero = int((batch.y[rows, c] > 0).sum())
            lines.append(
                f"  y[{c}] {channel:<14} 합계 {total:>10,.0f} / 1 이상 {nonzero:>3}행 / "
                f"결측 {int((~observed).sum())}행"
            )

        lines.append(
            f"  강우량(pgv 자리)  최소 {batch.pgv[rows].min().item():.1f} / "
            f"최대 {batch.pgv[rows].max().item():.1f}"
        )
        lines.append(
            f"  pi_ls 범위 {batch.pi_ls[rows].min().item():.3f}~{batch.pi_ls[rows].max().item():.3f} / "
            f"pi_lq(=FL) 범위 {batch.pi_lq[rows].min().item():.3f}~{batch.pi_lq[rows].max().item():.3f}"
        )

    if eval_gt is not None:
        lines.append(
            f"정답: {eval_gt.batch_size}행 / LS 평가 가능 {int(eval_gt.ls_eval_mask.sum())}행 "
            f"(1인 곳 {int(eval_gt.gt_ls[eval_gt.ls_eval_mask].sum())}) / "
            f"FL 평가 가능 {int(eval_gt.lq_eval_mask.sum())}행 "
            f"(1인 곳 {int(eval_gt.gt_lq[eval_gt.lq_eval_mask].sum())})"
        )

    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="풍수해 엑셀 3개를 모델 입력으로 바꿔 요약을 찍는다.")
    parser.add_argument("--stats", default="raw/풍수해_시군구별_통계데이터.xlsx")
    parser.add_argument("--material", default="raw/풍수해_시군구별_prior재료_강우.xlsx")
    parser.add_argument("--gt", default="validation/풍수해_LS_FL_GT.xlsx")
    parser.add_argument("--intensity", default=FloodConfig.intensity_column,
                        help="pgv 자리에 넣을 강우량 컬럼: rain_total(mm) 또는 rain_dmax(mm)")
    parser.add_argument("--housing-exposure", default=FloodConfig.housing_exposure_column,
                        help="주택 채널의 노출량 컬럼: households_general 또는 housing_units_2023")
    parser.add_argument("--placeholder-prior", type=float, default=None,
                        help="빈 prior를 채울 임시 숫자. 모양 점검 전용")
    parser.add_argument("--fl-na-as-zero", action="store_true",
                        help="침수 정답의 NA를 0(안 잠김)으로 본다")
    parser.add_argument("--mask-channel", action="append", default=[], choices=FLOOD_CHANNELS,
                        help="모델이 보지 않게 가릴 피해 채널. 여러 번 쓸 수 있다. 예: --mask-channel flooded")
    parser.add_argument("--no-report-as-missing", action="store_true",
                        help="피해 엑셀에 줄이 없어 0으로 채운 시군구를 0이 아니라 모름으로 본다")
    args = parser.parse_args()

    cfg = FloodConfig(
        intensity_column=args.intensity,
        housing_exposure_column=args.housing_exposure,
        placeholder_prior=args.placeholder_prior,
        fl_na_as_zero=args.fl_na_as_zero,
        mask_channels=tuple(args.mask_channel),
        no_report_as_missing=args.no_report_as_missing,
    )

    flood_batch, flood_gt = load_flood_eval_inputs(args.stats, args.material, args.gt, cfg)
    print(describe_batch(flood_batch, flood_gt))

    excluded_rows = load_flood_excluded_rows(args.stats, args.material, cfg)
    print(f"\n빠진 행: {len(excluded_rows)}")
    if len(excluded_rows):
        print(excluded_rows[[CODE_COLUMN, "event", "exclude_reason"]].to_string(index=False))
