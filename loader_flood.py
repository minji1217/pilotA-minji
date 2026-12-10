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
    y[:, 0]             사망                     사망
    y[:, 1]             중상                     실종
    y[:, 2]             경상                     부상 (한국 피해표는 중상·경상을 나누지 않음)
    y[:, 3]             전파                     이재민 (명)
    y[:, 4]             반파                     전파
    y[:, 5]             일부파손                 반파
    E[:, 0:4]           population (0:3)         population  (사람 수 4칸)
    E[:, 4:6]           households_general (3:6) households_general (집 수 2칸, 설정으로 바꿀 수 있음)

    주택 침수(동)는 FL을 거의 그대로 알려 주는 숫자라 피해 칸에 넣지 않고 FL 정답 쪽에 쓴다
    (지진도 피해 6칸과 정답이 따로였다). 일부파손 자리의 한국 칸 "소파"는 2020 장마에서 전국 0이라 못 쓴다.
    pgv                 PGV                      강우량 (기간 합계 또는 하루 최대)
    pi_ls               LS_prior(평균)           LS_prior
    pi_lq               LQ_prior(평균)           FL_prior  ← 두 번째 상태 자리에 침수(FL)를 넣는다
    z_wood              wooden_ratio 표준화      wooden_ratio(목조 집에 사는 세대 ÷ 집에 사는 세대, 2020.07 건축물대장) 표준화
    z_mtn               mountain_ratio 표준화    mountain_ratio(임야 ÷ 전체) 표준화 → LS prior의 κ·z_mtn
    log_k_ls            log(면적/7.5″ 칸)        log(면적/30″ 칸)  (LHASA 칸 크기, 설정으로 바꿈)
    log_k_lq            log(면적/15″ 칸)         0  (FL prior에 칸 개념이 생기면 설정으로 바꿈)
    log_cov_ls          log(판독 범위 비율)      0  (attach_flood_labels, 보고서 기반 행과 같은 규칙)
    ls_label / lq_label GT 라벨                  LS / FL 정답 (attach_flood_labels)
    event_idx           EVENTS 순서              FLOOD_EVENTS 순서

이 파일은 지진 최종 모델 브랜치(pilotA followup4-lq-J-labels)의 schema.PilotABatch에 맞춘 판이다.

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
import dataclasses
from dataclasses import dataclass
from pathlib import Path

import numpy as np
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
# 주택 침수(침수 칸)는 FL 정답에 쓰므로 모델 입력에서 뺐다.
FLOOD_CHANNELS: tuple[str, ...] = (
    "dead",
    "missing",
    "injured",
    "displaced",
    "full_collapse",
    "half_collapse",
)

FLOOD_DAMAGE_COLUMNS: dict[str, tuple[str, ...]] = {
    "dead": ("사망",),
    "missing": ("실종",),
    "injured": ("부상",),
    "displaced": ("이재민",),
    "full_collapse": ("전파",),
    "half_collapse": ("반파",),
}

# 사람 수를 세는 채널과 집 수를 세는 채널
PERSON_CHANNELS: frozenset[str] = frozenset({"dead", "missing", "injured", "displaced"})

CODE_COLUMN: str = "시군구코드"
CODE_WIDTH: int = 5
POPULATION_COLUMN: str = "population"

LS_PRIOR_COLUMN: str = "LS_prior"
FL_PRIOR_COLUMN: str = "FL_prior"

# GT 시트의 코드 칸 이름. 지진 LS_LF 엑셀처럼 muni_code를 먼저 찾고, 없으면 예전 이름 sgg_code를 찾는다.
GT_CODE_COLUMNS: tuple[str, ...] = ("muni_code", "sgg_code")

# 최종 모델(followup4-lq-J-labels)이 요구하는 공변량·면적 항의 원천 칸
SIDO_COLUMN: str = "시도"
WOOD_COLUMN: str = "wooden_ratio"        # 목조 비율 = 지진 wooden_ratio 자리 → z_wood. 일본은 목조 자료가 없어 단독주택 비율로 대신했고, 한국은 목조를 직접 쓴다 (detached_ratio는 엑셀에 비교용으로 남김)
MOUNTAIN_COLUMN: str = "mountain_ratio"  # 임야 ÷ 전체 면적 = 지진 mountain_ratio 자리 → z_mtn
AREA_COLUMN: str = "area_km2"            # prior·강우 시트의 시군구 면적

# 격자 칸 넓이를 잴 위도. 지진은 현청 소재지 위도(schema.PREFECTURE_CAPITAL_LAT)를 썼고,
# 여기서는 2020년 시·도청 소재지의 대략 위도(소수 둘째 자리)를 쓴다.
SIDO_CAPITAL_LAT: dict[str, float] = {
    "서울특별시": 37.57, "부산광역시": 35.18, "대구광역시": 35.87, "인천광역시": 37.46,
    "광주광역시": 35.16, "대전광역시": 36.35, "울산광역시": 35.54, "세종특별자치시": 36.48,
    "경기도": 37.27, "강원도": 37.89, "충청북도": 36.64, "충청남도": 36.66,
    "전라북도": 35.82, "전라남도": 34.82, "경상북도": 36.58, "경상남도": 35.24,
    "제주특별자치도": 33.49,
}
KM_PER_DEG_LAT: float = 111.32
KM_PER_DEG_LON_EQUATOR: float = 111.32
GT_LS_FLAG_COLUMN: str = "ls_flag"
GT_FL_FLAG_COLUMN: str = "fl_flag"

# 통계 시트의 note 컬럼. 피해 엑셀에 줄이 없어 0으로 채운 시군구에는 이 글로 시작하는 메모가 있다.
NOTE_COLUMN: str = "note"
NO_REPORT_NOTE_PREFIX: str = "피해 엑셀에 줄이 없어"
# 1 = 피해 엑셀에 있고 69개 항목 중 하나라도 0이 아닌 시군구. 0 = 엑셀에 없거나 모든 항목이 0.
DAMAGE_LISTED_COLUMN: str = "damage_listed"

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
        전파·반파 채널의 노출량 컬럼.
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
        예: ("displaced",) = 이재민 채널을 가린다.
        이재민은 주택 침수와 순위 상관 0.84(2020 장마)라 FL을 꽤 알려 주는 칸이어서, 가린 결과와 비교하려고 둔 선택지다.
        주의: 채널 하나를 전부 가리면 regression.py의 initialize_from_batch()가
        "Exposure 합은 모든 채널에서 0보다 커야 합니다"로 멈춘다. 학습까지 하려면 그쪽 확인이 필요하다.

    no_report_as_missing
        피해 엑셀에 줄이 없어 0으로 채운 시군구(note 컬럼에 표시)를 어떻게 볼지.
        False = 피해 0건으로 본다 (정부 공식 집계 기준).
        True  = "모름"으로 본다. 그 행의 피해 6채널이 모두 obs_mask=False가 된다.

    only_damage_listed
        True(기본) = 지진처럼 "피해 수치가 있는 시군구"만 모델에 쓴다 (2026-12-10 랩미팅 결정).
        통계 시트의 damage_listed 칸이 0인 행(피해 엑셀에 없거나 69개 항목이 모두 0)을 뺀다.
        그 칸이 없는 시트는 note로 알아본 "피해 엑셀에 줄이 없는" 행만 뺀다.
        False = 예전처럼 229개 시군구를 모두 쓴다.

    ls_cell_arcsec
        산사태 면적 항 log_k_ls = log(시군구 면적 / 칸 하나 넓이)의 칸 크기(초).
        지진은 USGS 7.5″ 칸이었고, LS prior 후보인 NASA LHASA는 30″(1/120도) 칸이라 기본값이 30이다.
        LS prior 자료가 바뀌면 그 자료의 칸 크기로 바꾼다.

    fl_cell_arcsec
        침수 면적 항 log_k_lq의 칸 크기(초). None이면 log_k_lq = 0 (k = 1).
        FL prior는 재료를 합쳐 시군구 하나에 0~1 숫자 하나를 만드는 방식이라 칸 개념이 아직 없다.
        합치는 규칙이 칸 단위 확률로 정해지면 그 칸 크기를 준다.
    """

    intensity_column: str = "rain_total(mm)"
    housing_exposure_column: str = "households_general"
    placeholder_prior: float | None = None
    fl_na_as_zero: bool = False
    mask_channels: tuple[str, ...] = ()
    no_report_as_missing: bool = False
    only_damage_listed: bool = True
    ls_cell_arcsec: float = 30.0
    fl_cell_arcsec: float | None = None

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


def _read_table(path: str | Path, sheet_name: str, code_column: str | tuple[str, ...]) -> pd.DataFrame:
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

    candidates = (code_column,) if isinstance(code_column, str) else tuple(code_column)
    header_row = None
    for row_idx, row in raw.iterrows():
        values = {str(value).strip() for value in row.tolist() if pd.notna(value)}
        found = [c for c in candidates if c in values]
        if found:
            header_row = int(row_idx)
            code_column = found[0]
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
        (*damage_columns, POPULATION_COLUMN, config.housing_exposure_column, SIDO_COLUMN, WOOD_COLUMN, MOUNTAIN_COLUMN),
        sheet_name=event,
        source="통계",
    )

    result = pd.DataFrame({CODE_COLUMN: df[CODE_COLUMN]})
    result["sido"] = df[SIDO_COLUMN].astype(str).str.strip()
    result["wood_ratio"] = pd.to_numeric(df[WOOD_COLUMN], errors="coerce").astype("float64")
    result["mountain_ratio"] = pd.to_numeric(df[MOUNTAIN_COLUMN], errors="coerce").astype("float64")

    # 피해 엑셀에 줄이 없어 0으로 채운 시군구. 통계 엑셀의 note 컬럼으로 알아본다.
    if NOTE_COLUMN in df.columns:
        no_report = df[NOTE_COLUMN].astype("string").str.strip().str.startswith(NO_REPORT_NOTE_PREFIX).fillna(False).astype(bool)
    elif config.no_report_as_missing:
        raise ValueError(f"[{event}] no_report_as_missing=True인데 통계 시트에 '{NOTE_COLUMN}' 컬럼이 없습니다.")
    else:
        no_report = pd.Series(False, index=df.index)
    result["no_report"] = no_report
    if DAMAGE_LISTED_COLUMN in df.columns:
        listed = pd.to_numeric(df[DAMAGE_LISTED_COLUMN], errors="coerce").eq(1)
    else:
        listed = ~no_report
    result["damage_listed"] = listed.astype(bool)

    for channel in FLOOD_CHANNELS:
        total = pd.Series(0.0, index=df.index)
        observed = pd.Series(True, index=df.index)

        # 여러 컬럼을 더하는 채널이 생기면 모든 컬럼이 있어야 관측된 것으로 본다.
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
        (LS_PRIOR_COLUMN, FL_PRIOR_COLUMN, config.intensity_column, AREA_COLUMN),
        sheet_name=event,
        source="prior·강우",
    )

    result = pd.DataFrame({CODE_COLUMN: df[CODE_COLUMN]})
    result["pi_ls"] = pd.to_numeric(df[LS_PRIOR_COLUMN], errors="coerce").astype("float64")
    result["pi_fl"] = pd.to_numeric(df[FL_PRIOR_COLUMN], errors="coerce").astype("float64")
    result["intensity"] = pd.to_numeric(df[config.intensity_column], errors="coerce").astype("float64")
    result["area_km2"] = pd.to_numeric(df[AREA_COLUMN], errors="coerce").astype("float64")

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

    has_covariates = merged[["wood_ratio", "mountain_ratio"]].notna().all(axis=1) & merged[["wood_ratio", "mountain_ratio"]].apply(lambda s: s.between(0, 1)).all(axis=1)
    has_area = merged["area_km2"].notna() & (merged["area_km2"] > 0)
    known_sido = merged["sido"].isin(SIDO_CAPITAL_LAT.keys())
    damage_listed = merged["damage_listed"] | (not config.only_damage_listed)

    usable = (
        has_material_row
        & has_prior
        & has_intensity
        & positive_intensity
        & has_exposure
        & positive_exposure
        & has_covariates
        & has_area
        & known_sido
        & damage_listed
    )

    excluded = merged.loc[~usable].copy()
    excluded["exclude_reason"] = ""
    excluded.loc[~has_material_row, "exclude_reason"] += "prior·강우 행 없음; "
    excluded.loc[has_material_row & ~has_prior, "exclude_reason"] += "prior 결측; "
    excluded.loc[has_material_row & ~has_intensity, "exclude_reason"] += "강우량 결측; "
    excluded.loc[has_intensity & ~positive_intensity, "exclude_reason"] += "강우량 0 이하; "
    excluded.loc[~has_exposure, "exclude_reason"] += "노출량 결측; "
    excluded.loc[has_exposure & ~positive_exposure, "exclude_reason"] += "노출량 0 이하; "
    excluded.loc[~has_covariates, "exclude_reason"] += "단독주택·산지 비율 결측 또는 0~1 밖; "
    excluded.loc[has_material_row & ~has_area, "exclude_reason"] += "면적 결측 또는 0 이하; "
    excluded.loc[~known_sido, "exclude_reason"] += "시도 이름을 위도표에서 못 찾음; "
    excluded.loc[~damage_listed, "exclude_reason"] += "피해 수치 없음(피해 엑셀에 없거나 모든 항목 0); "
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
    model_df = _standardize_covariates(model_df)
    return _add_log_k(model_df, config)


def _standardize_covariates(df: pd.DataFrame) -> pd.DataFrame:
    """
    지진 loader._standardize_vulnerability_covariates와 같은 규칙.
    최종 모델 행 전체를 기준으로 z-score를 만든다. 원비율은 그대로 두고 z_wood / z_mtn을 더한다.
        z_wood = (wooden_ratio - 평균) / 표준편차
        z_mtn  = (mountain_ratio - 평균) / 표준편차
    표준편차가 0이면 계수를 배울 수 없어서 멈춘다.
    """
    result = df.copy()
    for raw_column, z_column in (("wood_ratio", "z_wood"), ("mountain_ratio", "z_mtn")):
        std = result[raw_column].std()
        if not np.isfinite(std) or std == 0:
            raise ValueError(f"{raw_column}의 표준편차가 0이거나 계산되지 않습니다.")
        result[z_column] = (result[raw_column] - result[raw_column].mean()) / std
    return result


def _grid_cell_km2(lat_deg: np.ndarray, arcsec: float) -> np.ndarray:
    """위도 lat_deg에서 arcsec × arcsec 격자 한 칸의 넓이(km²). 지진 loader._grid_cell_km2와 같은 식."""
    deg = arcsec / 3600.0
    return (deg * KM_PER_DEG_LON_EQUATOR * np.cos(np.radians(lat_deg))) * (deg * KM_PER_DEG_LAT)


def _add_log_k(df: pd.DataFrame, config: FloodConfig) -> pd.DataFrame:
    """
    면적 항 (지진 후속실험 3과 같은 자리).
        log_k_ls = log(시군구 면적 / LS 칸 넓이)   칸 넓이는 시·도청 위도로 계산
        log_k_lq = log(시군구 면적 / FL 칸 넓이)   fl_cell_arcsec=None이면 0
    """
    result = df.copy()
    lat = result["sido"].map(SIDO_CAPITAL_LAT).to_numpy(dtype="float64")
    area = result["area_km2"].to_numpy(dtype="float64")
    result["log_k_ls"] = np.log(area / _grid_cell_km2(lat, config.ls_cell_arcsec))
    if config.fl_cell_arcsec is None:
        result["log_k_lq"] = 0.0
    else:
        result["log_k_lq"] = np.log(area / _grid_cell_km2(lat, config.fl_cell_arcsec))
    return result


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

    def as_float(column: str) -> torch.Tensor:
        return torch.tensor(df[column].to_numpy(dtype="float64"), dtype=DTYPE)

    batch = PilotABatch(
        y=torch.tensor(df[y_columns].to_numpy(dtype="float64"), dtype=DTYPE),
        E=torch.tensor(df[exposure_columns].to_numpy(dtype="float64"), dtype=DTYPE),
        pgv=as_float("intensity"),
        z_wood=as_float("z_wood"),
        z_mtn=as_float("z_mtn"),
        pi_ls=torch.tensor(df["pi_ls"].to_numpy(dtype="float64"), dtype=DTYPE),
        pi_lq=torch.tensor(df["pi_fl"].to_numpy(dtype="float64"), dtype=DTYPE),
        log_k_ls=as_float("log_k_ls"),
        log_k_lq=as_float("log_k_lq"),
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

    df = _read_table(gt_path, sheet_name, GT_CODE_COLUMNS)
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


def attach_flood_labels(model_batch: PilotABatch, eval_gt: EvalGroundTruthBatch) -> PilotABatch:
    """
    지진 loader.attach_ls_labels와 같은 자리. 정답을 학습 라벨로 붙인 새 batch를 돌려준다.

    - ls_label / ls_label_mask: 산사태 정답(0/1이 확정된 행만 mask=True)
    - lq_label / lq_label_mask: 침수 정답(같은 규칙). 최종 모델에서 b_LQ를 정답으로 배우는 자리다.
    - log_cov_ls: 전부 0 (cov = 1). 지진의 판독 범위 비율은 인벤토리 폴리곤이 있는 사건만 있었고,
      한국 정답은 보고서·기록 기반이라 지진의 "보고서 기반 행 cov = 1" 규칙과 같다.
    """
    B = model_batch.batch_size
    ls_label = torch.zeros(B, dtype=INDEX_DTYPE)
    ls_mask = torch.zeros(B, dtype=torch.bool)
    rows = eval_gt.model_row_idx[eval_gt.ls_eval_mask]
    ls_label[rows] = eval_gt.gt_ls[eval_gt.ls_eval_mask]
    ls_mask[rows] = True

    lq_label = torch.zeros(B, dtype=INDEX_DTYPE)
    lq_mask = torch.zeros(B, dtype=torch.bool)
    rows = eval_gt.model_row_idx[eval_gt.lq_eval_mask]
    lq_label[rows] = eval_gt.gt_lq[eval_gt.lq_eval_mask]
    lq_mask[rows] = True

    return dataclasses.replace(
        model_batch,
        log_cov_ls=torch.zeros(B, dtype=DTYPE),
        ls_label=ls_label,
        ls_label_mask=ls_mask,
        lq_label=lq_label,
        lq_label_mask=lq_mask,
    )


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
                        help="모델이 보지 않게 가릴 피해 채널. 여러 번 쓸 수 있다. 예: --mask-channel displaced")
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
