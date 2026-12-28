#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Streamlit-дашборд поверх football.db: турнирные таблицы, бомбардиры,
матчи с авторами голов, карточки игроков.

Запуск: .venv/bin/streamlit run app.py --server.port 8501 --server.headless true
"""
import os
import sqlite3

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")  # HF Spaces: writable cache

import matplotlib
import pandas as pd
import streamlit as st

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

st.set_page_config(page_title="Футбол — сезоны", page_icon="⚽", layout="wide")

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "football.db")

# порядок групп: A1, A2, B, C1–C3, D1, D2 (латинская A/C/D в «Группа A 1»,
# кириллическая А в «Группа А 2»)
GROUP_ORDER = ('CASE c."название" WHEN \'Группа A 1\' THEN 1 WHEN \'Группа А 2\' THEN 2 '
               'WHEN \'Группа A 3\' THEN 3 WHEN \'Группа B\' THEN 4 '
               'WHEN \'Группа B 1\' THEN 5 WHEN \'Группа B 2\' THEN 6 '
               'WHEN \'Группа C 1\' THEN 7 WHEN \'Группа C 2\' THEN 8 '
               'WHEN \'Группа C 3\' THEN 9 WHEN \'Группа D 1\' THEN 10 '
               'WHEN \'Группа D 2\' THEN 11 ELSE 12 END')

# родительный падеж для имён участников (для подписей вида «Команда Дениса»)
GENITIVE = {"Денис": "Дениса", "Дима": "Димы"}


def gen(name):
    return GENITIVE.get(name, name)


@st.cache_data(ttl=10)
def q(sql, params=()):
    con = sqlite3.connect(DB)
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def seasons_list():
    return q('SELECT "id", "название" FROM "сезоны" ORDER BY "id"')


def tournaments(season_id, kind=None):
    sql = ('SELECT c."id", c."название", c."тип" FROM "турниры" c '
           'WHERE c."сезон_id" = ?')
    params = [season_id]
    if kind:
        sql += ' AND c."тип" = ?'
        params.append(kind)
    sql += ' ORDER BY ' + GROUP_ORDER + ', c."id"'
    return q(sql, params)


def season_filter(default_all=True):
    """Фильтр сезона в сайдбаре: возвращает id сезона или None (все сезоны)."""
    seasons = seasons_list()
    with st.sidebar:
        choice = st.selectbox("Сезон", ["Все сезоны"] + seasons["название"].tolist(),
                              index=0 if default_all else 1)
    if choice == "Все сезоны":
        return None
    return int(seasons.loc[seasons["название"] == choice, "id"].iloc[0])


def tournament_filter(season_id, kinds=None):
    """Выбор турнира в сайдбаре. Названия турниров повторяются в каждом сезоне,
    поэтому без выбранного сезона подписи вида «1 сезон · Группа B»."""
    comps = q(
        'SELECT c."id" id, c."название" название, c."тип" тип, s."название" сезон '
        'FROM "турниры" c JOIN "сезоны" s ON s."id" = c."сезон_id"' +
        (' WHERE c."сезон_id" = ?' if season_id else '') +
        ' ORDER BY s."id", ' + GROUP_ORDER + ', c."id"',
        [season_id] if season_id else [])
    if kinds:
        comps = comps[comps["тип"].isin(kinds)]
    if season_id:
        labels = comps["название"].tolist()
    else:
        labels = (comps["сезон"] + " · " + comps["название"]).tolist()
    with st.sidebar:
        choice = st.selectbox("Турнир", ["Все турниры"] + labels)
    if choice == "Все турниры":
        return None
    return int(comps.iloc[labels.index(choice)]["id"])


# ---------------------------------------------------------------- страницы


def page_overview():
    st.title("⚽ Футбол — сезоны")
    season_id = season_filter()
    where, params = "", []
    if season_id:
        where = " WHERE s.\"id\" = ?"
        params = [season_id]

    stats = q(
        'SELECT '
        '(SELECT COUNT(*) FROM "матчи" m JOIN "турниры" c ON c."id" = m."турнир_id" '
        ' JOIN "сезоны" s ON s."id" = c."сезон_id"'
        + (' WHERE s."id" = ?' if season_id else '') + ') AS матчи, '
        '(SELECT COUNT(*) FROM "голы" g JOIN "матчи" m2 ON m2."id" = g."матч_id" '
        ' JOIN "турниры" c2 ON c2."id" = m2."турнир_id" JOIN "сезоны" s2 ON s2."id" = c2."сезон_id"'
        + (' WHERE s2."id" = ?' if season_id else '') + ') AS голы',
        params * 2)
    players = q('SELECT COUNT(*) n FROM "игроки"')["n"].iloc[0]
    matches, goals = int(stats["матчи"].iloc[0]), int(stats["голы"].iloc[0])

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Матчи", matches)
    m2.metric("Голы", goals)
    m3.metric("Голов за матч", f"{goals / matches:.1f}" if matches else "—")
    m4.metric("Игроков в базе", players)

    st.subheader("Финалы")
    finals = q(
        'SELECT s."название" сезон, c."название" турнир, t1."название" к1, m."голы1", '
        'm."голы2", t2."название" к2, m."пенальти1", m."пенальти2", m."пенальти_итог" итог '
        'FROM "матчи" m JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
        'WHERE m."стадия" = \'финал\'' + where +
        ' ORDER BY s."id"', params)
    rows = []
    for _, r in finals.iterrows():
        if r["пенальти1"] is not None and not pd.isna(r["пенальти1"]):
            score = f'{r["голы1"]}:{r["голы2"]} (пен {int(r["пенальти1"])}:{int(r["пенальти2"])})'
            winner = r["к1"] if r["пенальти1"] > r["пенальти2"] else r["к2"]
        elif r["голы1"] == r["голы2"] and r["итог"] in ("1", "2"):
            score = f'{r["голы1"]}:{r["голы2"]} (пен)'
            winner = r["к1"] if r["итог"] == "1" else r["к2"]
        else:
            score = f'{r["голы1"]}:{r["голы2"]}'
            winner = r["к1"] if r["голы1"] > r["голы2"] else r["к2"]
        rows.append({"Сезон": r["сезон"], "Турнир": r["турнир"], "Финал":
                     f'{r["к1"]} — {r["к2"]}', "Счёт": score, "🏆 Победитель": winner})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    st.subheader("Символические сборные")
    team = q(
        'SELECT s."название" сезон, p."имя" игрок, p."позиция" позиция, t."название" команда '
        'FROM "сборная_сезона" st JOIN "сезоны" s ON s."id" = st."сезон_id" '
        'JOIN "игроки" p ON p."id" = st."игрок_id" JOIN "команды" t ON t."id" = p."команда_id"'
        + where + ' ORDER BY s."id"', params)
    if not team.empty:
        for season in team["сезон"].unique():
            names = team[team["сезон"] == season]
            chips = " ".join(
                f'`{r["игрок"]} ({r["команда"]})`'
                for _, r in names.sort_values("позиция", na_position="last").iterrows())
            st.markdown(f"**{season}:** {chips}")

    st.subheader("Легенды команды года")
    legends = q(
        'SELECT p."имя" "Игрок", t."название" "Команда", COUNT(*) "Попаданий" '
        'FROM "сборная_сезона" sc JOIN "сезоны" s ON s."id" = sc."сезон_id" '
        'JOIN "игроки" p ON p."id" = sc."игрок_id" '
        'JOIN "команды" t ON t."id" = p."команда_id"' + where +
        ' GROUP BY p."id" ORDER BY "Попаданий" DESC, "Игрок"', params)
    if not legends.empty:
        show_all = st.checkbox(f"Показать всех ({len(legends)} игроков)",
                               key="ov_legends_all")
        shown = legends if show_all else legends.head(15)
        st.dataframe(shown.reset_index(drop=True), hide_index=True,
                     use_container_width=True,
                     height=38 + 35 * min(len(shown), 20))


STANDINGS_SQL = """
WITH стороны AS (
  SELECT m."турнир_id" tid, m."команда1_id" cid, m."голы1" gf, m."голы2" ga FROM "матчи" m
  UNION ALL
  SELECT m."турнир_id", m."команда2_id", m."голы2", m."голы1" FROM "матчи" m
)
SELECT t."название" AS "Команда", COUNT(*) AS "И",
       SUM(gf > ga) AS "В", SUM(gf = ga) AS "Н", SUM(gf < ga) AS "П",
       SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS "Очки",
       SUM(gf) AS "Забито", SUM(ga) AS "Пропущено", SUM(gf - ga) AS "Разница"
FROM стороны s
JOIN "команды" t ON t."id" = s.cid
JOIN "турниры" c ON c."id" = s.tid
JOIN "сезоны" se ON se."id" = c."сезон_id"
WHERE c."тип" = 'группа' {where}
GROUP BY t."id"
ORDER BY "Очки" DESC, "Разница" DESC, "Забито" DESC
"""


def page_tables():
    st.title("Турнирные таблицы")
    # по умолчанию последний сезон: «Все сезоны» рисуют ~190 таблиц,
    # и мобильный браузер падает по памяти
    season_id = season_filter(default_all=False)
    params = [season_id] if season_id else []
    groups = q(
        'SELECT se."название" сезон, c."название" турнир, c."id" cid '
        'FROM "турниры" c JOIN "сезоны" se ON se."id" = c."сезон_id" '
        'WHERE c."тип" = \'группа\'' + (" AND se.\"id\" = ?" if season_id else "") +
        ' ORDER BY se."id", ' + GROUP_ORDER + ', c."id"', params)
    for _, g in groups.iterrows():
        standings = q(STANDINGS_SQL.format(where=' AND c."id" = ?'), (int(g["cid"]),))
        standings = standings.reset_index(drop=True)
        standings.insert(0, "№", range(1, len(standings) + 1))
        st.subheader(f'{g["сезон"]} · {g["турнир"]}')
        styled = standings.style.hide(axis="index")
        styled = styled.background_gradient(subset=["Очки"], cmap="Greens", vmin=0)
        styled = styled.format({"Разница": "{:+d}"})
        st.dataframe(styled, use_container_width=True, hide_index=True,
                     height=38 + 35 * len(standings))


# ------------------------------------------------------- взлёты и падения

# дивизионы идут пирамидой: A выше B, B выше C, C выше D; полосы равной высоты.
# Позиция точки внутри полосы — доля места: 1-е место всегда верх полосы,
# последнее — низ; подпись на точке — «место/размер». Разные размеры групп
# по сезонам картину не искажают (с 23 сезона: A — 4 команды, B — 5).
DIV_ORDER = ("A", "B", "C", "D")
DIV_BAND_H = 10.0
DIV_BAND_COLORS = {"A": "#e8f5e9", "B": "#e3f2fd", "C": "#fff3e0", "D": "#fce4ec"}


def division(group_name):
    """Буква дивизиона из названия группы («Группа А 2» — с кириллической А)."""
    norm = group_name.replace("Группа А ", "Группа A ")
    for letter in "ABCD":
        if norm.startswith(f"Группа {letter}"):
            return letter
    return ""


JOURNEY_SQL = """
WITH стороны AS (
  SELECT m."турнир_id" tid, m."команда1_id" cid, m."голы1" gf, m."голы2" ga FROM "матчи" m
  UNION ALL
  SELECT m."турнир_id", m."команда2_id", m."голы2", m."голы1" FROM "матчи" m
),
табл AS (
  SELECT s."id" sid, s."название" сезон, c."id" cid, c."название" группа, t."название" команда,
         SUM(gf > ga) AS "В", SUM(gf = ga) AS "Н", SUM(gf < ga) AS "П",
         SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS "Очки",
         SUM(gf) AS "Забито", SUM(ga) AS "Пропущено"
  FROM стороны st
  JOIN "команды" t ON t."id" = st.cid
  JOIN "турниры" c ON c."id" = st.tid
  JOIN "сезоны" s ON s."id" = c."сезон_id"
  WHERE c."тип" = 'группа'
    -- разовый турнир с группами не участвует в пути команд по дивизионам
    AND s."название" != 'Второй турнир десятилетия'
  GROUP BY c."id", t."id"
)
SELECT sid, сезон, группа, команда, "В", "Н", "П", "Очки", "Забито", "Пропущено",
       ROW_NUMBER() OVER (PARTITION BY cid
                          ORDER BY "Очки" DESC, "Забито" - "Пропущено" DESC, "Забито" DESC) AS "Место"
FROM табл
ORDER BY sid, группа, "Место"
"""


def page_journey():
    st.title("🎢 Взлёты и падения")
    st.caption("Как команда двигалась по таблицам от сезона к сезону. Дивизионы — "
               "пирамида равных полос: A выше B, B выше C, C выше D. Точка внутри "
               "полосы — доля места: 1-е место всегда верх полосы, последнее — низ "
               "(подпись «место/размер»), поэтому разные размеры групп картину не ломают.")
    df = q(JOURNEY_SQL)
    if df.empty:
        st.info("Нет групповых турниров")
        return
    df["Дивизион"] = df["группа"].map(division)
    df["Место"] = df["Место"].astype(int)
    df["Размер"] = df.groupby(["sid", "группа"])["команда"].transform("count")
    df["Доля"] = (df["Место"] - 1) / df["Размер"].sub(1).replace(0, 1)
    df["Уровень"] = (df["Дивизион"].map({d: i for i, d in enumerate(DIV_ORDER)})
                     + df["Доля"]) * DIV_BAND_H
    df["Метка"] = (df["Дивизион"] + "·" + df["Место"].astype(str)
                   + " из " + df["Размер"].astype(str))

    season_order = list(dict.fromkeys(df.sort_values("sid")["сезон"]))
    x = {s: i for i, s in enumerate(season_order, 1)}
    n = len(season_order)

    teams = sorted(df["команда"].unique())
    sel = st.multiselect(
        "Команды", teams,
        default=[t for t in ("Финляндия", "Испания") if t in teams])
    if not sel:
        st.info("Выберите хотя бы одну команду")
        return
    show_bg = st.checkbox("Показать остальные команды фоном", value=True)

    fig, ax = plt.subplots(figsize=(11, 6.5))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    for i, (letter, color) in enumerate(DIV_BAND_COLORS.items()):
        lo, hi = i * DIV_BAND_H, (i + 1) * DIV_BAND_H
        ax.axhspan(lo, hi, color=color, zorder=0)
        ax.text(n + 0.45, (lo + hi) / 2, f"дивизион {letter}",
                va="center", ha="left", fontsize=9, color="#555555")

    if show_bg:
        for team in teams:
            if team in sel:
                continue
            sub = df[df["команда"] == team].sort_values("sid")
            ax.plot([x[s] for s in sub["сезон"]], sub["Уровень"],
                    color="#9e9e9e", linewidth=1, alpha=0.45, zorder=1)

    for i, team in enumerate(sel):
        sub = df[df["команда"] == team].sort_values("sid")
        ax.plot([x[s] for s in sub["сезон"]], sub["Уровень"], color=f"C{i}",
                linewidth=2.6, zorder=3, marker="o", markersize=7,
                markeredgecolor="white", markeredgewidth=1.2, label=team)
        if len(sel) <= 2:  # места подписываем точками, только когда линий мало
            for _, r in sub.iterrows():
                ax.annotate(f'{r["Место"]}/{r["Размер"]}', (x[r["сезон"]], r["Уровень"]),
                            textcoords="offset points", xytext=(0, 11),
                            ha="center", fontsize=8, color=f"C{i}", fontweight="bold")

    ax.set_xlim(0.4, n + 1.6)
    ax.set_xticks(range(1, n + 1))
    ax.set_xticklabels([s.replace(" сезон", "") for s in season_order])
    ax.set_xlabel("Сезон")
    ax.set_yticks([i * DIV_BAND_H + DIV_BAND_H / 2 for i in range(len(DIV_ORDER))])
    ax.set_yticklabels(DIV_ORDER, fontsize=11, fontweight="bold")
    ax.invert_yaxis()
    ax.grid(axis="x", color="#eceff1", zorder=0)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07),
              ncol=min(len(sel), 6), frameon=False)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.96, bottom=0.15)
    st.pyplot(fig, use_container_width=True)

    sub = df[df["команда"] == sel[0]].sort_values("sid").reset_index(drop=True)
    best = sub.loc[sub["Уровень"].idxmin()]
    in_div = sub["Дивизион"].value_counts()
    divs = sub["Дивизион"].tolist()
    transitions = [(a, b) for a, b in zip(divs, divs[1:]) if a != b]
    up = sum(b < a for a, b in transitions)  # A < B < C: смена в сторону A — вверх
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Лучший результат",
              f'{best["Место"]}-е из {int(best["Размер"])} · дивизион {best["Дивизион"]}',
              best["сезон"])
    m2.metric("Сезоны по дивизионам",
              " · ".join(f"{d}: {int(in_div.get(d, 0))}" for d in ("A", "B", "C")))
    m3.metric("Переходы вверх", f"⬆ {up}")
    m4.metric("Переходы вниз", f"⬇ {len(transitions) - up}")
    if len(sel) > 1:
        st.caption(f"Показатели — по команде «{sel[0]}».")

    st.subheader("Подробно по сезонам")
    rows = []
    for team in sel:
        t = df[df["команда"] == team].sort_values("sid").reset_index(drop=True)
        prev_div = None
        for _, r in t.iterrows():
            mark = ""
            if prev_div is not None and prev_div != r["Дивизион"]:
                mark = "⬆" if r["Дивизион"] < prev_div else "⬇"
            prev_div = r["Дивизион"]
            rows.append({
                "Команда": team, "Сезон": r["сезон"], "Группа": r["группа"],
                "Место": f'{int(r["Место"])} из {int(r["Размер"])}',
                "Очки": int(r["Очки"]),
                "В/Н/П": f'{int(r["В"])}-{int(r["Н"])}-{int(r["П"])}',
                "Мячи": f'{int(r["Забито"])}:{int(r["Пропущено"])}',
                "Переход": mark,
            })
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    with st.expander("Все команды одним списком"):
        pivot = df.pivot_table(index="команда", columns="sid",
                               values="Метка", aggfunc="first")
        order = (df.pivot_table(index="команда", columns="sid",
                                values="Уровень", aggfunc="first")
                 .sort_values(list(pivot.columns)[-1]).index)
        pivot = pivot.loc[order]
        pivot.columns = [df.loc[df["sid"] == c, "сезон"].iloc[0] for c in pivot.columns]
        st.dataframe(pivot, use_container_width=True)


def page_scorers():
    st.title("Бомбардиры")
    season_id = season_filter()
    with st.sidebar:
        teams = q('SELECT "название" FROM "команды" ORDER BY "название"')
        team = st.selectbox("Сборная", ["Все сборные"] + teams["название"].tolist())
    where, params = "", []
    if season_id:
        where = ' AND s."id" = ?'
        params = [season_id]
    if team != "Все сборные":
        where += ' AND t."название" = ?'
        params.append(team)

    goals_df = q(
        'SELECT p."имя" AS "Игрок", t."название" AS "Команда", '
        'SUM(CASE WHEN g."автогол" = 0 THEN 1 ELSE 0 END) AS "Голы" '
        'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
        'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "игроки" p ON p."id" = g."игрок_id" JOIN "команды" t ON t."id" = p."команда_id" '
        + where.strip().replace("AND", "WHERE", 1) +
        ' GROUP BY p."id"', params)
    ap_cond, ap_params = "", []
    if season_id:
        ap_cond = ' WHERE "сезон_id" = ?'
        ap_params = [season_id]
    if team != "Все сборные":
        ap_cond = (' AND' if ap_cond else ' WHERE') + ' "Команда" = ?'
        ap_params.append(team)
    ap = q('SELECT "Игрок", "Команда", SUM("Пасы") AS "Пасы" FROM "голевые_пасы"'
           + ap_cond + ' GROUP BY "Игрок", "Команда"', ap_params)
    df = goals_df.merge(ap, on=["Игрок", "Команда"], how="outer")
    df["Голы"] = df["Голы"].fillna(0).astype(int)
    df["Пасы"] = df["Пасы"].fillna(0).astype(int)
    df["Гол+Пас"] = df["Голы"] + df["Пасы"]
    df = df.sort_values(["Голы", "Пасы"], ascending=False).reset_index(drop=True)
    if df.empty:
        st.info("Нет данных")
        return

    top = df.head(15)
    tab_all, tab_s11 = st.tabs(["Все сезоны", "С 11 сезона"])
    with tab_all:
        c1, c2 = st.columns([3, 2])
        with c1:
            st.dataframe(top.reset_index(drop=True), hide_index=True, use_container_width=True)
        with c2:
            st.bar_chart(top.set_index("Игрок")["Голы"], horizontal=True, height=420)
    with tab_s11:
        # голы только с 11 сезона (полные протоколы с пометками по матчам)
        s11 = q(
            'SELECT p."имя" AS "Игрок", t."название" AS "Команда", '
            'SUM(CASE WHEN g."автогол" = 0 THEN 1 ELSE 0 END) AS "Голы", '
            'COUNT(DISTINCT m."id") AS "Матчей с голами" '
            'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
            'JOIN "игроки" p ON p."id" = g."игрок_id" JOIN "команды" t ON t."id" = p."команда_id" '
            "WHERE 1=1" + where +
            ' AND s."id" >= (SELECT "id" FROM "сезоны" WHERE "название" = \'11 сезон\')'
            ' GROUP BY p."id" ORDER BY "Голы" DESC, "Игрок"', params)
        # пасы с 11 сезона — только с известным турниром (по матчам
        # или по турниру); сезонные итоги 8–10 сезонов сюда не входят
        s11_ap = q(
            'SELECT p."имя" AS "Игрок", t."название" AS "Команда", '
            'SUM(ап."пасы") AS "Пасы" FROM ('
            'SELECT m."турнир_id", pm."игрок_id", pm."пасы" '
            'FROM "пасы_матча" pm JOIN "матчи" m ON m."id" = pm."матч_id" '
            'UNION ALL '
            'SELECT pt."турнир_id", pt."игрок_id", pt."пасы" FROM "пасы_турнира" pt'
            ') ап '
            'JOIN "турниры" c ON c."id" = ап."турнир_id" '
            'JOIN "сезоны" s ON s."id" = c."сезон_id" '
            'JOIN "игроки" p ON p."id" = ап."игрок_id" '
            'JOIN "команды" t ON t."id" = p."команда_id" '
            "WHERE 1=1" + where +
            ' AND s."id" >= (SELECT "id" FROM "сезоны" WHERE "название" = \'11 сезон\')'
            ' GROUP BY p."id", t."id"', params)
        s11 = s11.merge(s11_ap, on=["Игрок", "Команда"], how="outer")
        for col in ("Голы", "Матчей с голами", "Пасы"):
            s11[col] = s11[col].fillna(0).astype(int)
        s11["Гол+Пас"] = s11["Голы"] + s11["Пасы"]
        # сортировка по выбору: по голам, пасам или сумме
        sort_col = st.radio("Сортировать по", ["Голы", "Пасы", "Гол+Пас"],
                            horizontal=True, key="sort_s11")
        other = {"Голы": "Пасы", "Пасы": "Голы", "Гол+Пас": "Голы"}[sort_col]
        s11 = s11.sort_values([sort_col, other], ascending=False).reset_index(drop=True)
        if s11.empty:
            st.info("С 11 сезона голов нет (проверьте фильтр сезона)")
        else:
            c1, c2 = st.columns([3, 2])
            with c1:
                st.dataframe(s11.head(15).reset_index(drop=True), hide_index=True,
                             use_container_width=True)
            with c2:
                st.bar_chart(s11.head(15).set_index("Игрок")[sort_col], horizontal=True,
                             height=420)

    st.subheader("Голы по турнирам")
    by_t = q(
        'SELECT c."название" AS "Турнир", p."имя" AS "Игрок", '
        'SUM(CASE WHEN g."автогол" = 0 THEN 1 ELSE 0 END) AS "Голы" '
        'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
        'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "игроки" p ON p."id" = g."игрок_id" JOIN "команды" t ON t."id" = p."команда_id" '
        + where.strip().replace("AND", "WHERE", 1) +
        ' GROUP BY c."id", p."id" ORDER BY "Голы" DESC LIMIT 100', params)
    st.dataframe(by_t, hide_index=True, use_container_width=True, height=400)

    # голевые пасы (появились с 10 сезона)
    ap_cond, ap_params = "", []
    if season_id:
        ap_cond = ' WHERE "сезон_id" = ?'
        ap_params = [season_id]
    if team != "Все сборные":
        ap_cond = (' AND' if ap_cond else ' WHERE') + ' "Команда" = ?'
        ap_params.append(team)
    ap = q('SELECT "Сезон", COALESCE("Турнир", \'весь сезон\') AS "Турнир", '
           '"Игрок", "Команда", "Пасы" FROM "голевые_пасы"'
           + ap_cond + ' ORDER BY "Пасы" DESC', ap_params)
    if not ap.empty:
        st.subheader("Голевые пасы")
        st.dataframe(ap.head(20), hide_index=True, use_container_width=True,
                     height=38 + 35 * min(len(ap), 10))


def page_cup_scorers():
    st.title("🥇 Бомбардиры кубков")
    st.caption("Голы в кубковых турнирах. Новые кубки появляются здесь автоматически — "
               "по типу турнира в базе. В «Турнир десятилетия» входит и его групповой "
               "этап (решение пользователя). В колонке «Пасы» — только пасы, "
               "относящиеся к этому кубку (по матчам или по турниру).")
    season_id = season_filter()
    season_cond = ' AND s."id" = ?' if season_id else ""
    season_params = [season_id] if season_id else []

    cups = q('SELECT DISTINCT c."название" AS название FROM "турниры" c '
             'JOIN "сезоны" s ON s."id" = c."сезон_id" '
             "WHERE c.\"тип\" IN ('кубок','ЛЧ')" + season_cond + ' ORDER BY название',
             season_params)
    if cups.empty:
        st.info("Нет кубковых турниров")
        return

    # «Турнир десятилетия»: в бомбардиры кубка входит и его групповой этап
    EXTRA_GROUP_SEASON = {"Турнир десятилетия": "Второй турнир десятилетия"}

    def cup_cond(name):
        """WHERE-условие отбора матчей кубка (+ групповой этап, если есть)."""
        cond = "WHERE c.\"тип\" IN ('кубок','ЛЧ') AND c.\"название\" = ?"
        params = [name]
        extra = EXTRA_GROUP_SEASON.get(name)
        if extra:
            cond += " OR (c.\"тип\" = 'группа' AND s.\"название\" = ?)"
            params.append(extra)
        if season_id:
            cond += ' AND s."id" = ?'
            params.append(season_id)
        return cond, params

    base_from = ('FROM "голы" g '
                 'JOIN "матчи" m ON m."id" = g."матч_id" '
                 'JOIN "турниры" c ON c."id" = m."турнир_id" '
                 'JOIN "сезоны" s ON s."id" = c."сезон_id" '
                 'JOIN "игроки" p ON p."id" = g."игрок_id" '
                 'JOIN "команды" t ON t."id" = g."команда_id" ')

    tabs = st.tabs(cups["название"].tolist())
    for name, tab in zip(cups["название"].tolist(), tabs):
        with tab:
            cond, params = cup_cond(name)
            alltime = q('SELECT p."имя" AS "Игрок", t."название" AS "Команда", '
                        'SUM(g."автогол" = 0) AS "Голы", '
                        'COUNT(DISTINCT s."id") AS "Сезонов", '
                        'COUNT(DISTINCT m."id") AS "Матчей с голами" '
                        + base_from + cond +
                        ' GROUP BY p."id" ORDER BY "Голы" DESC, "Игрок"', params)
            if alltime.empty:
                st.info(f"В «{name}» пока нет голов")
                continue
            ap_cond, ap_params = cup_cond(name)
            ap = q('SELECT p."имя" AS "Игрок", t."название" AS "Команда", '
                   'SUM(ап."пасы") AS "Пасы" FROM ('
                   'SELECT m."турнир_id" tid, pm."игрок_id", pm."пасы" '
                   'FROM "пасы_матча" pm JOIN "матчи" m ON m."id" = pm."матч_id" '
                   'UNION ALL '
                   'SELECT pt."турнир_id", pt."игрок_id", pt."пасы" '
                   'FROM "пасы_турнира" pt'
                   ') ап JOIN "турниры" c ON c."id" = ап.tid '
                   'JOIN "сезоны" s ON s."id" = c."сезон_id" '
                   'JOIN "игроки" p ON p."id" = ап."игрок_id" '
                   'JOIN "команды" t ON t."id" = p."команда_id" '
                   + ap_cond + ' GROUP BY p."id", t."id"', ap_params)
            alltime = alltime.merge(ap, on=["Игрок", "Команда"], how="left")
            alltime["Пасы"] = alltime["Пасы"].fillna(0).astype(int)
            alltime["Гол+Пас"] = alltime["Голы"] + alltime["Пасы"]
            alltime = alltime[["Игрок", "Команда", "Голы", "Пасы", "Гол+Пас",
                               "Сезонов", "Матчей с голами"]]

            best = alltime.iloc[0]
            m1, m2, m3 = st.columns(3)
            m1.metric("Лучший бомбардир", f'{best["Игрок"]} ({best["Команда"]})',
                      f"{int(best['Голы'])} голов")
            m2.metric("Сезонов в базе", int(alltime["Сезонов"].max()))
            m3.metric("Забивали игроки", len(alltime))

            top = alltime.head(15)
            c1, c2 = st.columns([3, 2])
            with c1:
                st.dataframe(top.reset_index(drop=True), hide_index=True,
                             use_container_width=True)
            with c2:
                st.bar_chart(top.set_index("Игрок")["Голы"], horizontal=True,
                             height=420)

            st.subheader("По сезонам")
            by_season = q('SELECT s."название" AS "Сезон", p."имя" AS "Игрок", '
                          't."название" AS "Команда", SUM(g."автогол" = 0) AS "Голы" '
                          + base_from + cond +
                          ' GROUP BY s."id", p."id" ORDER BY s."id", "Голы" DESC',
                          params)
            st.dataframe(by_season, hide_index=True, use_container_width=True,
                         height=400)


# --------------------------------------------------------------- рекорды

SCORING_BY_CATEGORY_SQL = """
WITH голы_категории AS (
  SELECT s."id" sid, s."название" "Сезон",
         CASE
           WHEN s."название" GLOB '[0-9]* сезон'
                AND REPLACE(c."название", 'Группа А ', 'Группа A ') LIKE 'Группа A%' THEN 'Группа A'
           WHEN s."название" GLOB '[0-9]* сезон'
                AND c."название" LIKE 'Группа B%' THEN 'Группа B'
           WHEN s."название" GLOB '[0-9]* сезон'
                AND c."название" LIKE 'Группа C%' THEN 'Группа C'
           WHEN s."название" GLOB '[0-9]* сезон'
                AND c."название" LIKE 'Группа D%' THEN 'Группа D'
           ELSE c."название"
         END "Категория",
         p."имя" "Игрок", t."название" "Страна", SUM(g."автогол" = 0) "Голы"
  FROM "голы" g
  JOIN "игроки" p ON p."id" = g."игрок_id"
  JOIN "команды" t ON t."id" = p."команда_id"
  JOIN "матчи" m ON m."id" = g."матч_id"
  JOIN "турниры" c ON c."id" = m."турнир_id"
  JOIN "сезоны" s ON s."id" = c."сезон_id"
  -- группы — только основных сезонов («N сезон»); группы спец-турниров
  -- (Второй турнир десятилетия и т.п.) и групповые стадии кубков не считаются.
  -- «Кубок лиги» и «Лига чемпионов» — рекорд по турниру целиком.
  WHERE c."тип" IN ('группа', 'кубок', 'ЛЧ')
    AND (c."тип" != 'группа' OR s."название" GLOB '[0-9]* сезон')
  GROUP BY s."id", "Категория", p."id"
)
SELECT "Категория", "Игрок", "Страна", "Голы", "Сезон", sid
FROM голы_категории
ORDER BY "Голы" DESC, sid
"""

RECORD_ICONS = {"Группа A": "⚽", "Группа B": "⚽", "Группа C": "⚽", "Группа D": "⚽",
                "Кубок лиги": "🏆", "Лига чемпионов": "⭐", "Лига наций": "🌍",
                "Чемпионат мира": "🌎"}


def _plural_gol(n):
    n = int(n)
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} гол"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} гола"
    return f"{n} голов"


def page_records():
    st.title("🏅 Рекорды")
    st.caption("Лучший бомбардирский сезон в каждом турнире. Группы A 1 и А 2 идут "
               "вместе как «Группа A», C 1–C 3 — как «Группа C», D 1 и D 2 — как "
               "«Группа D». Голы — без автоголов. Считаются только группы "
               "основных сезонов; группы спец-турниров и групповые стадии "
               "кубков в рекордах не участвуют.")

    df = q(SCORING_BY_CATEGORY_SQL)
    if df.empty:
        st.info("Нет данных")
        return
    records = df[df.groupby("Категория")["Голы"].transform("max") == df["Голы"]]

    groups_first = {"Группа A": 0, "Группа B": 1, "Группа C": 2, "Группа D": 3}
    cats = sorted(records["Категория"].unique(),
                  key=lambda c: (groups_first.get(c, 9), c))

    for row_start in range(0, len(cats), 3):
        cols = st.columns(3)
        for col, cat in zip(cols, cats[row_start:row_start + 3]):
            holders = records[records["Категория"] == cat]
            with col:
                with st.container(border=True):
                    st.markdown(f'##### {RECORD_ICONS.get(cat, "🏅")} {cat}')
                    for _, r in holders.iterrows():
                        st.markdown(
                            f'**{r["Игрок"]}** ({r["Страна"]}) — '
                            f'{_plural_gol(r["Голы"])} · {r["Сезон"]}')

    st.subheader("Все рекордсмены одним списком")
    st.dataframe(records.drop(columns="sid").rename(columns={"Категория": "Турнир"}),
                 hide_index=True, use_container_width=True)

    with st.expander("Контекст: топ-5 снайперских сезонов по каждому турниру"):
        top5 = (df.sort_values(["Голы", "sid"], ascending=[False, True])
                  .groupby("Категория").head(5))
        st.dataframe(top5.drop(columns="sid").rename(columns={"Категория": "Турнир"}),
                     hide_index=True, use_container_width=True, height=420)


def page_matches():
    st.title("Матчи")
    season_id = season_filter()
    comp_id = tournament_filter(season_id)

    where, params = [], []
    if season_id:
        where.append('s."id" = ?')
        params.append(season_id)
    if comp_id:
        where.append('c."id" = ?')
        params.append(comp_id)
    cond = ("WHERE " + " AND ".join(where)) if where else ""

    df = q(
        'SELECT m."id" mid, s."название" "Сезон", c."название" "Турнир", '
        'COALESCE(m."стадия", \'\') "Стадия", m."номер_тура" "№", '
        't1."название" "Команда 1", m."голы1" g1, m."голы2" g2, t2."название" "Команда 2", '
        'm."пенальти1" p1, m."пенальти2" p2, m."примечание" "Примечание" '
        'FROM "матчи" m JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" ' + cond +
        ' ORDER BY s."id", c."id", m."номер_тура"', params)
    if df.empty:
        st.info("Нет матчей по выбранным фильтрам")
        return

    def score(r):
        s = f'{int(r["g1"])}:{int(r["g2"])}'
        if r["p1"] is not None and not pd.isna(r["p1"]):
            s += f' ({int(r["p1"])}:{int(r["p2"])})'
        return s

    view = pd.DataFrame({
        "№": df["№"], "Стадия": df["Стадия"],
        "Матч": df["Команда 1"] + " — " + df["Команда 2"],
        "Счёт": [score(r) for _, r in df.iterrows()],
        "Турнир": df["Турнир"], "Сезон": df["Сезон"],
    })
    st.dataframe(view, hide_index=True, use_container_width=True,
                 column_config={"Счёт": st.column_config.TextColumn(width="small")})

    st.subheader("Протокол матча")
    labels = [f'{r["Сезон"]} · {r["Турнир"]} · {r["Команда 1"]} {score(r)} {r["Команда 2"]}'
              for _, r in df.iterrows()]
    idx = st.selectbox("Матч", range(len(labels)),
                       format_func=lambda i: labels[i])
    m = df.iloc[idx]
    goals = q(
        'SELECT t."название" команда, p."имя" игрок, g."автогол" автогол, g."минута" минута '
        'FROM "голы" g JOIN "игроки" p ON p."id" = g."игрок_id" '
        'JOIN "команды" t ON t."id" = g."команда_id" '
        'WHERE g."матч_id" = ? ORDER BY g."id"', (int(m["mid"]),))
    c1, c2 = st.columns(2)
    for col, team in ((c1, m["Команда 1"]), (c2, m["Команда 2"])):
        with col:
            st.markdown(f"**{team}**")
            rows = goals[goals["команда"] == team]
            if rows.empty:
                st.write("—")
            # по автору: число голов и минуты (если записаны — с ЛЧ 25 сезона)
            scorers = []
            for (name, og), grp in rows.groupby(["игрок", "автогол"], sort=False):
                minutes = [f"{int(x)}'" for x in grp["минута"] if not pd.isna(x)]
                scorers.append((name, og, len(grp), minutes))
            for name, og, n, minutes in sorted(scorers, key=lambda x: (-x[2], x[0])):
                mark = " 🔴АГ" if og else ""
                mins = f" ({', '.join(minutes)})" if minutes else ""
                st.write(f"{name}{mark} — {n}{mins}")
    assists = q(
        'SELECT t."название" команда, p."имя" игрок, a."пасы" пасы '
        'FROM "пасы_матча" a JOIN "игроки" p ON p."id" = a."игрок_id" '
        'JOIN "команды" t ON t."id" = a."команда_id" '
        'WHERE a."матч_id" = ? ORDER BY a."пасы" DESC', (int(m["mid"]),))
    if not assists.empty:
        st.markdown("**Голевые пасы**")
        ca1, ca2 = st.columns(2)
        for col, team in ((ca1, m["Команда 1"]), (ca2, m["Команда 2"])):
            with col:
                st.markdown(f"**{team}**")
                rows = assists[assists["команда"] == team]
                if rows.empty:
                    st.write("—")
                for _, r in rows.iterrows():
                    st.write(f'{r["игрок"]} — {int(r["пасы"])}')
    ratings = q(
        'SELECT t."название" команда, p."имя" игрок, mp."рейтинг" рейтинг, '
        'mp."сейвы" сейвы, mp."оборона" оборона, '
        '(SELECT COALESCE(SUM(z."звёзды"), 0) FROM "звёзды_матча" z WHERE z."матч_id" = mp."матч_id" '
        'AND z."игрок_id" = mp."игрок_id") звезда '
        'FROM "статистика_игроков" mp '
        'JOIN "игроки" p ON p."id" = mp."игрок_id" '
        'JOIN "команды" t ON t."id" = p."команда_id" '
        'WHERE mp."матч_id" = ?', (int(m["mid"]),))
    stars_any = q(
        'SELECT t."название" команда, p."имя" игрок FROM "звёзды_матча" z '
        'JOIN "игроки" p ON p."id" = z."игрок_id" '
        'JOIN "команды" t ON t."id" = p."команда_id" '
        'WHERE z."матч_id" = ?', (int(m["mid"]),))
    if not ratings.empty or not stars_any.empty:
        st.markdown("**Рейтинги и звёзды матча**")
        cr1, cr2 = st.columns(2)
        for col, team in ((cr1, m["Команда 1"]), (cr2, m["Команда 2"])):
            with col:
                st.markdown(f"**{team}**")
                rows = ratings[ratings["команда"] == team]
                extra = stars_any[stars_any["команда"] == team]
                shown = set(rows["игрок"])
                if rows.empty and extra.empty:
                    st.write("—")
                for _, r in rows.sort_values("рейтинг", ascending=False).iterrows():
                    parts = []
                    if r["рейтинг"] is not None and not pd.isna(r["рейтинг"]):
                        parts.append(f'{r["рейтинг"]:.1f}')
                    if r["сейвы"]:
                        parts.append(f'{int(r["сейвы"])} сейв.')
                    if r["оборона"]:
                        parts.append(f'{int(r["оборона"])} обор.')
                    if r["звезда"]:
                        parts.append("⭐" * int(r["звезда"]))
                    if parts:
                        st.write(f'{r["игрок"]} — {", ".join(parts)}')
                for _, r in extra.iterrows():  # звезда без рейтинга и сейвов
                    if r["игрок"] not in shown:
                        st.write(f'{r["игрок"]} — ⭐')
    if m["Примечание"] and not pd.isna(m["Примечание"]):
        st.info(f'📝 {m["Примечание"]}')


def page_players():
    st.title("Игроки")
    season_id = season_filter()

    players = q(
        'SELECT p."id" id, p."имя" имя, t."название" команда, p."позиция" позиция, '
        'COALESCE((SELECT SUM(g."автогол" = 0) FROM "голы" g WHERE g."игрок_id" = p."id"), 0) голы '
        'FROM "игроки" p JOIN "команды" t ON t."id" = p."команда_id" ORDER BY голы DESC, имя')
    label = players.apply(
        lambda r: f'{r["имя"]} ({r["команда"]}) — {int(r["голы"])}', axis=1).tolist()
    idx = st.selectbox("Игрок", range(len(label)), format_func=lambda i: label[i])
    p = players.iloc[idx]
    pid = int(p["id"])

    m1, m2, m3, m4, m5, m6, m7, m8 = st.columns(8)
    m1.metric("Голы", int(p["голы"]))
    autos = q('SELECT COUNT(*) n FROM "голы" WHERE "игрок_id" = ? AND "автогол" = 1', (pid,))
    m2.metric("Автоголы", int(autos["n"].iloc[0]))
    in_team = q('SELECT COUNT(*) n FROM "сборная_сезона" WHERE "игрок_id" = ?', (pid,))
    m3.metric("Сборные сезона", int(in_team["n"].iloc[0]))
    saves = q('SELECT (SELECT COALESCE(SUM("сейвы"), 0) FROM "сейвы_сезона" '
              'WHERE "игрок_id" = ?) + '
              '(SELECT COALESCE(SUM("сейвы"), 0) FROM "статистика_игроков" '
              'WHERE "игрок_id" = ?) n', (pid, pid))
    m4.metric("Сейвы", int(saves["n"].iloc[0]))
    passes = q('SELECT COALESCE(SUM("Пасы"), 0) n FROM "голевые_пасы" '
               'WHERE "Игрок" = ? AND "Команда" = ?', (p["имя"], p["команда"]))
    m5.metric("Голевые пасы", int(passes["n"].iloc[0]))
    dfn = q('SELECT (SELECT COALESCE(SUM("оборона"), 0) FROM "оборона_сезона" '
            'WHERE "игрок_id" = ?) + '
            '(SELECT COALESCE(SUM("оборона"), 0) FROM "статистика_игроков" '
            'WHERE "игрок_id" = ?) n', (pid, pid))
    m6.metric("Оборона", int(dfn["n"].iloc[0]))
    stq = q('SELECT (SELECT COALESCE(SUM("звёзды"), 0) FROM "звёзды_сезона" '
            'WHERE "игрок_id" = ?) + '
            '(SELECT COALESCE(SUM("звёзды"), 0) FROM "звёзды_матча" WHERE "игрок_id" = ?) n', (pid, pid))
    m7.metric("Звёзды матча", int(stq["n"].iloc[0]))
    rtg = q('SELECT COUNT("рейтинг") n, ROUND(AVG("рейтинг"), 2) avg '
            'FROM "статистика_игроков" WHERE "игрок_id" = ?', (pid,))
    m8.metric("Рейтинг",
              f'{rtg["avg"].iloc[0]:.2f}' if rtg["n"].iloc[0] else "—",
              f'{int(rtg["n"].iloc[0])} оценок' if rtg["n"].iloc[0] else None)

    # фильтр по сезону для «общих» таблиц (представления с колонкой сезон_id)
    league_cond = ' WHERE "сезон_id" = ?' if season_id else ""
    league_params = [season_id] if season_id else []

    tab_goals, tab_passes, tab_saves, tab_def, tab_stars, tab_ratings = st.tabs(
        ["Голы", "Пасы", "Сейвы", "Оборона", "Звёзды", "Рейтинги"])

    with tab_goals:
        cond, params = "WHERE g.\"игрок_id\" = ?", [pid]
        if season_id:
            cond += ' AND s."id" = ?'
            params.append(season_id)

        by_season = q(
            'SELECT s."название" "Сезон", SUM(g."автогол" = 0) "Голы", '
            'COUNT(DISTINCT m."id") "Матчи с голами" '
            'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
            + cond + ' GROUP BY s."id"', params)
        if by_season.empty:
            st.info("Голов за выбранный сезон нет")
        else:
            st.subheader("По сезонам")
            st.dataframe(by_season, hide_index=True, use_container_width=True)

            st.subheader("По турнирам")
            st.dataframe(q(
                'SELECT s."название" "Сезон", c."название" "Турнир", SUM(g."автогол" = 0) "Голы" '
                'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
                'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
                + cond + ' GROUP BY s."id", c."id" ORDER BY s."id"', params),
                hide_index=True, use_container_width=True)

            st.subheader("Матчи с голами")
            st.dataframe(q(
                'SELECT s."название" "Сезон", c."название" "Турнир", '
                't1."название" "Команда 1", m."голы1" || \':\' || m."голы2" "Счёт", '
                't2."название" "Команда 2", COUNT(*) "Голы игрока" '
                'FROM "голы" g JOIN "матчи" m ON m."id" = g."матч_id" '
                'JOIN "турниры" c ON c."id" = m."турнир_id" JOIN "сезоны" s ON s."id" = c."сезон_id" '
                'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
                'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
                + cond + ' GROUP BY m."id" ORDER BY s."id", c."id", m."номер_тура"', params),
                hide_index=True, use_container_width=True)

    with tab_passes:
        pwhere = 'WHERE "Игрок" = ? AND "Команда" = ?'
        pparams = [p["имя"], p["команда"]]
        if season_id:
            pwhere += ' AND "сезон_id" = ?'
            pparams.append(season_id)
        mine = q('SELECT "Сезон", COALESCE("Турнир", \'весь сезон\') AS "Турнир", "Пасы" '
                 'FROM "голевые_пасы" ' + pwhere + ' ORDER BY "сезон_id"', pparams)
        if mine.empty:
            total_p = passes["n"].iloc[0]
            if total_p:
                st.info(f"За выбранный сезон пасов нет — за карьеру всего {int(total_p)}")
            else:
                st.info("Голевых пасов нет ни в одном сезоне")
        else:
            st.subheader("По сезонам")
            st.dataframe(mine, hide_index=True, use_container_width=True)
        ap = q('SELECT "Сезон", COALESCE("Турнир", \'весь сезон\') AS "Турнир", '
               '"Игрок", "Команда", "Пасы" FROM "голевые_пасы"'
               + league_cond + ' ORDER BY "Пасы" DESC', league_params)
        if not ap.empty:
            st.subheader("Все игроки")
            st.dataframe(ap, hide_index=True, use_container_width=True,
                         height=38 + 35 * min(len(ap), 10))
            if not season_id:
                career_p = (ap.groupby(["Игрок", "Команда"], as_index=False)
                              .agg(**{"Сезонов": ("Сезон", "nunique"),
                                      "Всего пасов": ("Пасы", "sum")})
                              .sort_values("Всего пасов", ascending=False))
                st.caption("Суммарно за все сезоны")
                st.dataframe(career_p, hide_index=True, use_container_width=True,
                             height=38 + 35 * min(len(career_p), 8))

    with tab_saves:
        swhere = 'WHERE sv."игрок_id" = ?'
        sparams = [pid]
        if season_id:
            swhere += ' AND s."id" = ?'
            sparams.append(season_id)
        mine_s = q('SELECT "Сезон", SUM("Сейвы") "Сейвы" FROM ('
                   'SELECT s."название" "Сезон", sv."сейвы" "Сейвы" '
                   'FROM "сейвы_сезона" sv JOIN "сезоны" s ON s."id" = sv."сезон_id" '
                   'WHERE sv."игрок_id" = ?' + (' AND s."id" = ?' if season_id else '') +
                   ' UNION ALL '
                   'SELECT s."название", mp."сейвы" FROM "статистика_игроков" mp '
                   'JOIN "матчи" m ON m."id" = mp."матч_id" '
                   'JOIN "турниры" c ON c."id" = m."турнир_id" '
                   'JOIN "сезоны" s ON s."id" = c."сезон_id" '
                   'WHERE mp."игрок_id" = ? AND mp."сейвы" > 0'
                   + (' AND s."id" = ?' if season_id else '') + ') '
                   'GROUP BY "Сезон" ORDER BY MIN("Сезон")',
                   [pid] + ([season_id] if season_id else [])
                   + [pid] + ([season_id] if season_id else []))
        if mine_s.empty:
            total_s = saves["n"].iloc[0]
            if total_s:
                st.info(f"За выбранный сезон сейвов нет — за карьеру всего {int(total_s)}")
            else:
                st.info("Сейвов нет ни в одном сезоне (не вратарь или данных нет)")
        else:
            st.subheader("По сезонам")
            st.dataframe(mine_s, hide_index=True, use_container_width=True)
        gk = q('SELECT "Сезон", "Вратарь", "Команда", "Сейвы" FROM "сейвы_вратарей"'
               + league_cond + ' ORDER BY "Сейвы" DESC', league_params)
        if not gk.empty:
            st.subheader("Все вратари")
            st.dataframe(gk, hide_index=True, use_container_width=True,
                         height=38 + 35 * min(len(gk), 10))
            if not season_id:
                career = (gk.groupby(["Вратарь", "Команда"], as_index=False)
                            .agg(**{"Сезонов": ("Сезон", "nunique"),
                                    "Всего сейвов": ("Сейвы", "sum")})
                            .sort_values("Всего сейвов", ascending=False))
                st.caption("Суммарно за все сезоны")
                st.dataframe(career, hide_index=True, use_container_width=True,
                             height=38 + 35 * min(len(career), 8))
        # сейвы, записанные по-матчево (со Второго турнира десятилетия)
        mine_v = q(
            'SELECT s."название" "Сезон", c."название" "Турнир", '
            'COALESCE(m."стадия", \'\') "Стадия", '
            't1."название" "Команда 1", m."голы1" || \':\' || m."голы2" "Счёт", '
            't2."название" "Команда 2", mp."сейвы" "Сейвы" '
            'FROM "статистика_игроков" mp '
            'JOIN "матчи" m ON m."id" = mp."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" '
            'JOIN "сезоны" s ON s."id" = c."сезон_id" '
            'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
            'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
            'WHERE mp."игрок_id" = ? AND mp."сейвы" > 0'
            + (' AND s."id" = ?' if season_id else '') +
            ' ORDER BY s."id", m."номер_тура"',
            [pid] + ([season_id] if season_id else []))
        if not mine_v.empty:
            st.subheader("Матчи с сейвами")
            st.dataframe(mine_v, hide_index=True, use_container_width=True)

    with tab_def:
        dwhere = 'WHERE sv."игрок_id" = ?'
        dparams = [pid]
        if season_id:
            dwhere += ' AND s."id" = ?'
            dparams.append(season_id)
        mine_d = q('SELECT "Сезон", SUM("Действия") "Действия" FROM ('
                   'SELECT s."название" "Сезон", sv."оборона" "Действия" '
                   'FROM "оборона_сезона" sv JOIN "сезоны" s ON s."id" = sv."сезон_id" '
                   'WHERE sv."игрок_id" = ?' + (' AND s."id" = ?' if season_id else '') +
                   ' UNION ALL '
                   'SELECT s."название", mp."оборона" FROM "статистика_игроков" mp '
                   'JOIN "матчи" m ON m."id" = mp."матч_id" '
                   'JOIN "турниры" c ON c."id" = m."турнир_id" '
                   'JOIN "сезоны" s ON s."id" = c."сезон_id" '
                   'WHERE mp."игрок_id" = ? AND mp."оборона" > 0'
                   + (' AND s."id" = ?' if season_id else '') + ') '
                   'GROUP BY "Сезон" ORDER BY MIN("Сезон")',
                   [pid] + ([season_id] if season_id else [])
                   + [pid] + ([season_id] if season_id else []))
        if mine_d.empty:
            total_d = dfn["n"].iloc[0]
            if total_d:
                st.info(f"За выбранный сезон действий в защите нет — за карьеру "
                        f"всего {int(total_d)}")
            else:
                st.info("Действий в защите нет ни в одном сезоне")
        else:
            st.subheader("По сезонам")
            st.dataframe(mine_d, hide_index=True, use_container_width=True)
        dl = q('SELECT "Сезон", "Игрок", "Команда", "Оборона" FROM "оборона_игроков"'
               + league_cond + ' ORDER BY "Оборона" DESC', league_params)
        if not dl.empty:
            st.subheader("Все игроки")
            st.dataframe(dl, hide_index=True, use_container_width=True,
                         height=38 + 35 * min(len(dl), 10))
            if not season_id:
                career_d = (dl.groupby(["Игрок", "Команда"], as_index=False)
                              .agg(**{"Сезонов": ("Сезон", "nunique"),
                                      "Всего действий": ("Оборона", "sum")})
                              .sort_values("Всего действий", ascending=False))
                st.caption("Суммарно за все сезоны")
                st.dataframe(career_d, hide_index=True, use_container_width=True,
                             height=38 + 35 * min(len(career_d), 8))

    with tab_stars:
        twhere = 'WHERE sv."игрок_id" = ?'
        tparams = [pid]
        if season_id:
            twhere += ' AND s."id" = ?'
            tparams.append(season_id)
        mine_t = q('SELECT "Сезон", SUM("Звёзды") "Звёзды" FROM ('
                   'SELECT s."название" "Сезон", sv."звёзды" "Звёзды" '
                   'FROM "звёзды_сезона" sv JOIN "сезоны" s ON s."id" = sv."сезон_id" '
                   'WHERE sv."игрок_id" = ?' + (' AND s."id" = ?' if season_id else '') +
                   ' UNION ALL '
                   'SELECT s."название", SUM(z."звёзды") FROM "звёзды_матча" z '
                   'JOIN "матчи" m ON m."id" = z."матч_id" '
                   'JOIN "турниры" c ON c."id" = m."турнир_id" '
                   'JOIN "сезоны" s ON s."id" = c."сезон_id" '
                   'WHERE z."игрок_id" = ?'
                   + (' AND s."id" = ?' if season_id else '') + ' '
                   'GROUP BY s."id") '
                   'GROUP BY "Сезон" ORDER BY MIN("Сезон")',
                   [pid] + ([season_id] if season_id else [])
                   + [pid] + ([season_id] if season_id else []))
        if mine_t.empty:
            total_t = stq["n"].iloc[0]
            if total_t:
                st.info(f"За выбранный сезон звёзд нет — за карьеру всего {int(total_t)}")
            else:
                st.info("Звёзд матча нет ни в одном сезоне")
        else:
            st.subheader("По сезонам")
            st.dataframe(mine_t, hide_index=True, use_container_width=True)
        tl = q('SELECT "Сезон", "Игрок", "Команда", "Звёзды" FROM "звёзды_игроков"'
               + league_cond + ' ORDER BY "Звёзды" DESC', league_params)
        # звёзды, записанные по-матчево (со Второго турнира десятилетия)
        mine_m = q(
            'SELECT s."название" "Сезон", c."название" "Турнир", '
            'COALESCE(m."стадия", \'\') "Стадия", '
            't1."название" "Команда 1", m."голы1" || \':\' || m."голы2" "Счёт", '
            't2."название" "Команда 2" '
            'FROM "звёзды_матча" z '
            'JOIN "матчи" m ON m."id" = z."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" '
            'JOIN "сезоны" s ON s."id" = c."сезон_id" '
            'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
            'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
            'WHERE z."игрок_id" = ?' + (' AND s."id" = ?' if season_id else '') +
            ' ORDER BY s."id", m."номер_тура"',
            [pid] + ([season_id] if season_id else []))
        if not mine_m.empty:
            st.subheader("Матчи со звездой")
            st.dataframe(mine_m, hide_index=True, use_container_width=True)
        if not tl.empty:
            st.subheader("Все игроки")
            st.dataframe(tl, hide_index=True, use_container_width=True,
                         height=38 + 35 * min(len(tl), 10))
            if not season_id:
                career_t = (tl.groupby(["Игрок", "Команда"], as_index=False)
                              .agg(**{"Сезонов": ("Сезон", "nunique"),
                                      "Всего звёзд": ("Звёзды", "sum")})
                              .sort_values("Всего звёзд", ascending=False))
                st.caption("Суммарно за все сезоны")
                st.dataframe(career_t, hide_index=True, use_container_width=True,
                             height=38 + 35 * min(len(career_t), 8))

    with tab_ratings:
        # оценки за матч — только со Второго турнира десятилетия
        rwhere = 'WHERE mp."игрок_id" = ? AND mp."рейтинг" IS NOT NULL'
        rparams = [pid]
        if season_id:
            rwhere += ' AND s."id" = ?'
            rparams.append(season_id)
        mine_r = q(
            'SELECT s."название" "Сезон", ROUND(AVG(mp."рейтинг"), 2) "Средний рейтинг", '
            'COUNT(*) "Оценок" FROM "статистика_игроков" mp '
            'JOIN "матчи" m ON m."id" = mp."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" '
            'JOIN "сезоны" s ON s."id" = c."сезон_id" ' + rwhere + ' GROUP BY s."id" '
            'ORDER BY s."id"', rparams)
        if mine_r.empty:
            total_r = rtg["n"].iloc[0]
            if total_r:
                st.info(f"За выбранный сезон оценок нет — за карьеру всего {int(total_r)}")
            else:
                st.info("Оценок пока нет — рейтинги ведутся со Второго турнира десятилетия")
        else:
            st.subheader("По сезонам")
            st.dataframe(mine_r, hide_index=True, use_container_width=True)
        best_r = q(
            'SELECT s."название" "Сезон", c."название" "Турнир", '
            'COALESCE(m."стадия", \'\') "Стадия", '
            't1."название" "Команда 1", m."голы1" || \':\' || m."голы2" "Счёт", '
            't2."название" "Команда 2", mp."рейтинг" "Рейтинг" '
            'FROM "статистика_игроков" mp '
            'JOIN "матчи" m ON m."id" = mp."матч_id" '
            'JOIN "турниры" c ON c."id" = m."турнир_id" '
            'JOIN "сезоны" s ON s."id" = c."сезон_id" '
            'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
            'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
            + rwhere + ' ORDER BY mp."рейтинг" DESC, s."id"', rparams)
        if not best_r.empty:
            st.subheader("Оценённые матчи")
            st.dataframe(best_r, hide_index=True, use_container_width=True)
        lead_r = q('SELECT "Сезон", "Игрок", "Команда", ROUND(AVG("Рейтинг"), 2) '
                   '"Средний рейтинг", COUNT(*) "Оценок" FROM "рейтинги_матчей"'
                   + league_cond + ' GROUP BY "Игрок", "Команда" '
                   'ORDER BY "Средний рейтинг" DESC', league_params)
        if not lead_r.empty:
            st.subheader("Лучшие по среднему рейтингу")
            st.dataframe(lead_r, hide_index=True, use_container_width=True,
                         height=38 + 35 * min(len(lead_r), 10))


def page_h2h():
    st.title("Противостояния")
    season_id = season_filter()

    def _score_str(r):
        s = f'{int(r["g1"])}:{int(r["g2"])}'
        if r["p1"] is not None and not pd.isna(r["p1"]):
            s += f' ({int(r["p1"])}:{int(r["p2"])})'
        elif r["g1"] == r["g2"] and r.get("итог") in ("1", "2"):
            s += " (пен)"
        return s

    def _result_for(r, name):
        """Итог матча с точки зрения команды name (пенальти решают исход)."""
        home = r["к1"] == name
        g_my, g_opp = (r["g1"], r["g2"]) if home else (r["g2"], r["g1"])
        if g_my == g_opp:
            if r["p1"] is not None and not pd.isna(r["p1"]):
                p_my, p_opp = (r["p1"], r["p2"]) if home else (r["p2"], r["p1"])
                return "В (пен)" if p_my > p_opp else "П (пен)"
            if r.get("итог") in ("1", "2"):
                won = (r["итог"] == "1") == home
                return "В (пен)" if won else "П (пен)"
        return "В" if g_my > g_opp else ("Н" if g_my == g_opp else "П")

    teams = q('SELECT "id", "название" FROM "команды" ORDER BY "название"')
    names = teams["название"].tolist()
    defaults = [n for n in ("Финляндия", "Испания") if n in names]
    c1, c2 = st.columns(2)
    with c1:
        n1 = st.selectbox("Команда 1", names,
                          index=names.index(defaults[0]) if defaults else 0)
    with c2:
        n2 = st.selectbox("Команда 2", [n for n in names if n != n1],
                          index=0 if not defaults or defaults[1] == n1
                          else [n for n in names if n != n1].index(defaults[1]))
    id1 = int(teams.loc[teams["название"] == n1, "id"].iloc[0])
    id2 = int(teams.loc[teams["название"] == n2, "id"].iloc[0])

    cond = ("WHERE (m.\"команда1_id\" = ? AND m.\"команда2_id\" = ?) "
            "OR (m.\"команда1_id\" = ? AND m.\"команда2_id\" = ?)")
    params = [id1, id2, id2, id1]
    if season_id:
        cond += ' AND s."id" = ?'
        params.append(season_id)

    h2h = q(
        'SELECT s."название" "Сезон", c."название" "Турнир", m."стадия" "Стадия", '
        'm."номер_тура" "№", t1."название" "к1", m."голы1" "g1", m."голы2" "g2", '
        't2."название" "к2", m."пенальти1" "p1", m."пенальти2" "p2", '
        'm."пенальти_итог" "итог" '
        'FROM "матчи" m '
        'JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" ' + cond +
        ' ORDER BY s."id", c."id", m."номер_тура"', params)
    if h2h.empty:
        st.info(f"{n1} и {n2} ещё не играли между собой")
        return

    results = [_result_for(r, n1) for _, r in h2h.iterrows()]
    w1 = sum(r.startswith("В") for r in results)
    dr = sum(r == "Н" for r in results)
    w2 = sum(r.startswith("П") for r in results)
    gf1 = sum(int(r["g1"]) if r["к1"] == n1 else int(r["g2"]) for _, r in h2h.iterrows())
    gf2 = sum(int(r["g1"]) if r["к1"] == n2 else int(r["g2"]) for _, r in h2h.iterrows())

    st.subheader(f"{n1} — {n2}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"Победы: {n1}", w1)
    m2.metric("Ничьи", dr)
    m3.metric(f"Победы: {n2}", w2)
    m4.metric("Голы", f"{gf1} : {gf2}")

    view = pd.DataFrame({
        "Сезон": h2h["Сезон"], "Турнир": h2h["Турнир"],
        "Стадия": h2h["Стадия"].fillna(""),
        "Матч": h2h["к1"] + " — " + h2h["к2"],
        "Счёт": [_score_str(r) for _, r in h2h.iterrows()],
        f"Итог: {n1}": results,
    })
    st.dataframe(view, hide_index=True, use_container_width=True)

    # баланс команды 1 против всех соперников
    cond2, params2 = 'WHERE m."команда1_id" = ? OR m."команда2_id" = ?', [id1, id1]
    if season_id:
        cond2 += ' AND s."id" = ?'
        params2.append(season_id)
    allm = q(
        'SELECT s."название" "Сезон", t1."название" "к1", t2."название" "к2", '
        'm."голы1" "g1", m."голы2" "g2", m."пенальти1" "p1", m."пенальти2" "p2" '
        'FROM "матчи" m '
        'JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" ' + cond2 +
        ' ORDER BY s."id", c."id", m."номер_тура"', params2)
    rows = []
    for _, r in allm.iterrows():
        if r["к1"] == n1:
            opp, gf, ga = r["к2"], int(r["g1"]), int(r["g2"])
        else:
            opp, gf, ga = r["к1"], int(r["g2"]), int(r["g1"])
        rows.append({"Соперник": opp, "Забито": gf, "Пропущено": ga,
                     "Итог": _result_for(r, n1)})
    bal = pd.DataFrame(rows)
    table = bal.groupby("Соперник").agg(
        Матчи=("Итог", "size"),
        В=("Итог", lambda x: x.str.startswith("В").sum()),
        Н=("Итог", lambda x: (x == "Н").sum()),
        П=("Итог", lambda x: x.str.startswith("П").sum()),
        Забито=("Забито", "sum"), Пропущено=("Пропущено", "sum"),
    ).sort_values(["Матчи", "В"], ascending=False).reset_index()
    st.subheader(f"{n1}: баланс против всех соперников")
    st.dataframe(table, hide_index=True, use_container_width=True)


FORM_COLORS = {
    "В": ("#1b5e20", "#a5d6a7"),   # тёмно-зелёный текст на светло-зелёном
    "Н": ("#6d5800", "#fff59d"),   # тёмно-жёлтый на жёлтом
    "П": ("#7f1d1d", "#ef9a9a"),   # тёмно-красный на светло-красном
}


def _form_cell(value):
    if value in FORM_COLORS:
        fg, bg = FORM_COLORS[value]
        return f"background-color: {bg}; color: {fg}; font-weight: 600"
    return ""


def page_form():
    st.title("Форма команд")
    st.caption("Полоса результатов каждой команды в порядке проведения матчей: "
               "🟩 победа · 🟨 ничья · 🟥 поражение. Цифры в шапке — номер матча команды.")

    seasons = seasons_list()
    season_name = st.selectbox("Сезон", seasons["название"].tolist(),
                               index=len(seasons) - 1)
    season_id = int(seasons.loc[seasons["название"] == season_name, "id"].iloc[0])
    groups = tournaments(season_id, kind="группа")
    if groups.empty:
        st.info("В этом сезоне нет групповых турниров")
        return
    gname = st.selectbox("Группа", groups["название"].tolist())
    cid = int(groups.loc[groups["название"] == gname, "id"].iloc[0])

    matches = q(
        'SELECT m."номер_тура", t1."название" к1, m."голы1" g1, m."голы2" g2, '
        't2."название" к2 FROM "матчи" m '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
        'WHERE m."турнир_id" = ? ORDER BY m."номер_тура"', (cid,))
    if matches.empty:
        st.info("В этой группе нет матчей")
        return

    # последовательность результатов каждой команды в хронологии турнира
    seq = {}
    for _, r in matches.iterrows():
        for team, gf, ga in ((r["к1"], r["g1"], r["g2"]), (r["к2"], r["g2"], r["g1"])):
            res = "В" if gf > ga else ("Н" if gf == ga else "П")
            pts = {"В": 3, "Н": 1, "П": 0}[res]
            seq.setdefault(team, []).append((res, pts, gf - ga))

    order = sorted(seq, key=lambda t: (-sum(p for _, p, _ in seq[t]),
                                       -sum(d for _, _, d in seq[t])))
    n_games = max(len(v) for v in seq.values())

    rows = []
    for pos, team in enumerate(order, 1):
        row = {"№": pos, "Команда": team}
        for i in range(n_games):
            row[str(i + 1)] = seq[team][i][0] if i < len(seq[team]) else ""
        row["Очки"] = sum(p for _, p, _ in seq[team])
        rows.append(row)
    form_df = pd.DataFrame(rows)

    game_cols = [str(i + 1) for i in range(n_games)]
    styled = form_df.style.hide(axis="index")
    paint = getattr(styled, "map", None) or styled.applymap
    styled = paint(_form_cell, subset=game_cols)
    st.dataframe(styled, use_container_width=True, hide_index=True,
                 height=40 + 35 * len(form_df),
                 column_config={"Очки": st.column_config.NumberColumn(width="small")})

    st.subheader("Ход турнира")
    metric = st.radio("Метрика", ["Очки", "Разница голов"], horizontal=True)
    mi = 1 if metric == "Очки" else 2
    chart = pd.DataFrame({
        team: pd.Series([v[mi] for v in seq[team]]).cumsum() for team in order
    }, index=range(1, n_games + 1))
    st.line_chart(chart, x_label="Матч команды", y_label=metric)


def page_rivals():
    pair = q('SELECT DISTINCT u1."имя" "n1", u2."имя" "n2" FROM "матчи" m '
             'JOIN "участники" u1 ON u1."id" = m."игрок1_id" '
             'JOIN "участники" u2 ON u2."id" = m."игрок2_id" LIMIT 1')
    if pair.empty:
        st.info("В базе нет данных об участниках матчей")
        return
    n1, n2 = pair.iloc[0]["n1"], pair.iloc[0]["n2"]
    st.title(f"⚔️ {n1} — {n2}")
    st.caption(f"{n1} играет командой из левой колонки протокола, {n2} — из правой")
    season_id = season_filter()

    cond, params = "", []
    if season_id:
        cond = ' WHERE s."id" = ?'
        params = [season_id]
    df = q(
        'SELECT s."id" "sid", s."название" "Сезон", c."название" "Турнир", '
        'COALESCE(m."стадия", \'\') "Стадия", '
        'm."номер_тура" "№", t1."название" "к1", m."голы1" "g1", m."голы2" "g2", '
        't2."название" "к2", m."пенальти1" "p1", m."пенальти2" "p2", '
        'm."пенальти_итог" "итог" '
        'FROM "матчи" m '
        'JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" ' + cond +
        ' ORDER BY s."id", c."id", m."номер_тура"', params)
    if df.empty:
        st.info("Нет матчей по выбранному сезону")
        return

    def _score(r):
        s = f'{int(r["g1"])}:{int(r["g2"])}'
        if r["p1"] is not None and not pd.isna(r["p1"]):
            s += f' ({int(r["p1"])}:{int(r["p2"])})'
        elif r["g1"] == r["g2"] and r.get("итог") in ("1", "2"):
            s += " (пен)"
        return s

    def _res(r):
        """Итог для игрока 1 (левая команда); ничьи, решённые пенальти, идут в победу."""
        if r["g1"] == r["g2"]:
            if r["p1"] is not None and not pd.isna(r["p1"]):
                return "В (пен)" if r["p1"] > r["p2"] else "П (пен)"
            if r.get("итог") in ("1", "2"):
                return "В (пен)" if r["итог"] == "1" else "П (пен)"
        return "В" if r["g1"] > r["g2"] else ("Н" if r["g1"] == r["g2"] else "П")

    results = [_res(r) for _, r in df.iterrows()]
    w1 = sum(r.startswith("В") for r in results)
    dr = sum(r == "Н" for r in results)
    w2 = sum(r.startswith("П") for r in results)
    pens1 = sum(r == "В (пен)" for r in results)
    pens2 = sum(r == "П (пен)" for r in results)
    gf1, gf2 = int(df["g1"].sum()), int(df["g2"].sum())
    total = len(df)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Матчи", total)
    m2.metric(f"Победы: {gen(n1)}", w1)
    m3.metric("Ничьи", dr)
    m4.metric(f"Победы: {gen(n2)}", w2)
    st.caption(f"Голы: {gf1} : {gf2} · по пенальти: {n1} — {pens1}, {n2} — {pens2} · "
               f"доля побед {gen(n1)}: {w1 / total:.0%}")

    st.subheader("🏆 Финалы турниров")
    fin = q(
        'SELECT s."название" "Сезон", c."название" "Турнир", '
        't1."название" "к1", m."голы1" "g1", m."голы2" "g2", t2."название" "к2", '
        'm."пенальти1" "p1", m."пенальти2" "p2", m."пенальти_итог" "итог" '
        'FROM "матчи" m '
        'JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
        'WHERE m."стадия" = \'финал\' AND c."тип" IN (\'кубок\', \'ЛЧ\') '
        'ORDER BY s."id", c."id"')
    if fin.empty:
        st.info("Финалов в базе нет")
    else:
        fin_names = fin["Турнир"].replace({"Турнир десятилетия": "Кубок десятилетия"})
        order = ["Кубок лиги", "Лига чемпионов", "Кубок десятилетия",
                 "Лига наций", "Чемпионат мира"]
        fin = fin.assign(ТурнирК=pd.Categorical(
            fin_names, categories=order + sorted(set(fin_names) - set(order))))

        def _fin_side(r):
            if r["итог"] in ("1", "2"):
                return r["итог"]
            if r["g1"] != r["g2"]:
                return "1" if r["g1"] > r["g2"] else "2"
            if r["p1"] is not None and not pd.isna(r["p1"]) and r["p1"] != r["p2"]:
                return "1" if r["p1"] > r["p2"] else "2"
            return None

        sides = [_fin_side(r) for _, r in fin.iterrows()]
        f1 = sum(s == "1" for s in sides)
        f2 = sum(s == "2" for s in sides)
        a, b, c3 = st.columns(3)
        a.metric("Финалов", len(fin))
        b.metric(f"Выиграл {gen(n1)}", f1)
        c3.metric(f"Выиграл {gen(n2)}", f2)
        st.caption("Все финалы кубковых турниров за всю историю, "
                   "без учёта фильтра сезона")
        per_t = (fin.assign(Сторона=sides)
                    .groupby("ТурнирК", observed=True)
                    .agg(Финалов=("Сторона", "size"),
                         **{f"Победы {gen(n1)}": ("Сторона", lambda x: (x == "1").sum()),
                            f"Победы {gen(n2)}": ("Сторона", lambda x: (x == "2").sum())})
                    .reset_index().rename(columns={"ТурнирК": "Турнир"}))
        st.dataframe(per_t, hide_index=True, use_container_width=True)
        with st.expander("Все финалы"):
            winners = []
            for (_, r), s in zip(fin.iterrows(), sides):
                winners.append(r["к1"] if s == "1" else (r["к2"] if s == "2" else "—"))
            fv = pd.DataFrame({
                "Сезон": fin["Сезон"], "Турнир": fin["ТурнирК"],
                f"Команда {gen(n1)}": fin["к1"],
                "Счёт": [_score(r) for _, r in fin.iterrows()],
                f"Команда {gen(n2)}": fin["к2"], "Победитель": winners,
            })
            st.dataframe(fv, hide_index=True, use_container_width=True,
                         column_config={"Счёт": st.column_config.TextColumn(width="small")})

    st.subheader("По сезонам")
    # порядок сезонов — по id в базе (= хронология): «Первый турнир десятилетия»
    # идёт после 10 сезона и перед 11 сезоном
    per = (df.assign(Итог=results, Г1=df["g1"], Г2=df["g2"])
             .groupby("sid")
             .agg(Сезон=("Сезон", "first"),
                  Матчи=("Итог", "size"),
                  В=("Итог", lambda x: x.str.startswith("В").sum()),
                  Н=("Итог", lambda x: (x == "Н").sum()),
                  П=("Итог", lambda x: x.str.startswith("П").sum()),
                  **{f"Голы {gen(n1)}": ("Г1", "sum"), f"Голы {gen(n2)}": ("Г2", "sum")})
             .reset_index(drop=True))
    # высота с запасом на 6 строк — дальше таблица скроллится
    st.dataframe(per, hide_index=True, use_container_width=True,
                 height=38 + 35 * min(len(per), 6))

    st.subheader("Все матчи")
    view = pd.DataFrame({
        "Сезон": df["Сезон"], "Турнир": df["Турнир"], "Стадия": df["Стадия"],
        f"Команда {gen(n1)}": df["к1"], "Счёт": [_score(r) for _, r in df.iterrows()],
        f"Команда {gen(n2)}": df["к2"],
        f"Итог для {gen(n1)}": results,
    })
    st.dataframe(view, hide_index=True, use_container_width=True,
                 column_config={"Счёт": st.column_config.TextColumn(width="small")})


def page_users_teams():
    st.title("🎮 Команды игроков")
    st.caption("Какими сборными играли Денис и Дима и чего с ними добились")
    season_id = season_filter()

    cond, params = "", []
    if season_id:
        cond = ' WHERE s."id" = ?'
        params = [season_id]
    df = q(
        'SELECT u1."имя" "и1", u2."имя" "и2", t1."название" "к1", m."голы1" "g1", '
        'm."голы2" "g2", t2."название" "к2", m."пенальти1" "p1", m."пенальти2" "p2" '
        'FROM "матчи" m '
        'JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" s ON s."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
        'JOIN "участники" u1 ON u1."id" = m."игрок1_id" '
        'JOIN "участники" u2 ON u2."id" = m."игрок2_id" ' + cond +
        ' ORDER BY s."id", c."id", m."номер_тура"', params)
    if df.empty:
        st.info("Нет матчей по выбранному сезону")
        return

    rows = []
    for _, r in df.iterrows():
        for name, team, gf, ga, pf, pa in (
                (r["и1"], r["к1"], r["g1"], r["g2"], r["p1"], r["p2"]),
                (r["и2"], r["к2"], r["g2"], r["g1"], r["p2"], r["p1"])):
            if gf == ga and pf is not None and not pd.isna(pf):
                res = "В" if pf > pa else "П"
            else:
                res = "В" if gf > ga else ("Н" if gf == ga else "П")
            rows.append({"Игрок": name, "Команда": team,
                         "Забито": int(gf), "Пропущено": int(ga), "Итог": res})
    allr = pd.DataFrame(rows)

    names = list(dict.fromkeys([r["и1"] for _, r in df.iterrows()] +
                               [r["и2"] for _, r in df.iterrows()]))
    tabs = st.tabs(names)
    for name, tab in zip(names, tabs):
        with tab:
            sub = allr[allr["Игрок"] == name]
            agg = sub.groupby("Команда").agg(
                Матчи=("Итог", "size"),
                В=("Итог", lambda x: (x == "В").sum()),
                Н=("Итог", lambda x: (x == "Н").sum()),
                П=("Итог", lambda x: (x == "П").sum()),
                Забито=("Забито", "sum"), Пропущено=("Пропущено", "sum"),
            )
            agg["Винрейт, %"] = (100 * agg["В"] / agg["Матчи"]).round(0).astype(int)

            regular = agg[agg["Матчи"] >= 3]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Команд", len(agg))
            m2.metric("Любимая", agg["Матчи"].idxmax(),
                      f"{int(agg['Матчи'].max())} матчей")
            if not regular.empty:
                best = regular.sort_values(["Винрейт, %", "В"], ascending=False).index[0]
                worst = regular.sort_values(["Винрейт, %", "В"]).index[0]
                m3.metric("Лучшая (от 3 матчей)", best,
                          f"{int(regular.loc[best, 'Винрейт, %'])}% побед")
                m4.metric("Худшая (от 3 матчей)", worst,
                          f"{int(regular.loc[worst, 'Винрейт, %'])}% побед")

            sort_by = st.radio("Сортировать по", ["Матчам", "Винрейту"],
                               horizontal=True, key=f"sort_{name}")
            table = agg.sort_values(
                ["Матчи", "В"] if sort_by == "Матчам" else ["Винрейт, %", "Матчи"],
                ascending=False).reset_index()
            c1, c2 = st.columns([5, 3])
            with c1:
                st.dataframe(table, hide_index=True, use_container_width=True,
                             height=40 + 35 * len(table))
            with c2:
                st.bar_chart(table.set_index("Команда")["В"], horizontal=True)


def page_titles():
    st.title("👑 Титулы команд")
    st.caption("Титулы групп — только основной турнир («N сезон»); групповые этапы "
               "разовых турниров (турниры десятилетия и т.п.) в зачёт не идут. "
               "Победы в Группах A 1 и А 2 считаются категорией «Группа A», "
               "в Группах C 1–C 3 — «Группа C», в Группах D 1 и D 2 — «Группа D».")
    season_id = season_filter()

    def cat(name):
        # «Группа А 2» пишется с кириллической А — приводим к латинской A
        norm = name.replace("Группа А ", "Группа A ")
        for c in ("A", "B", "C", "D"):
            if norm.startswith(f"Группа {c}"):
                return f"Группа {c}"
        return name

    where, params = "", []
    if season_id:
        where = ' AND se."id" = ?'
        params = [season_id]

    # победители групп — первая строка таблицы; только основной турнир:
    # сезоны «N сезон», группы разовых турниров (Второй турнир десятилетия
    # и будущие спецтурниры) в титулы не попадают
    rows = []
    groups = q(
        'SELECT se."название" сезон, c."название" турнир, c."id" cid '
        'FROM "турниры" c JOIN "сезоны" se ON se."id" = c."сезон_id" '
        'WHERE c."тип" = \'группа\' AND se."название" LIKE \'% сезон\'' + where +
        ' ORDER BY se."id", ' + GROUP_ORDER + ', c."id"', params)
    for _, g in groups.iterrows():
        table = q(STANDINGS_SQL.format(where=' AND c."id" = ?'), (int(g["cid"]),))
        rows.append({"Сезон": g["сезон"], "Турнир": g["турнир"],
                     "Категория": cat(g["турнир"]),
                     "Победитель": table.iloc[0]["Команда"]})

    # победители кубков — итог финала (пенальти решают)
    finals = q(
        'SELECT se."название" сезон, c."название" турнир, t1."название" к1, m."голы1", '
        'm."голы2", t2."название" к2, m."пенальти1", m."пенальти2", m."пенальти_итог" итог '
        'FROM "матчи" m JOIN "турниры" c ON c."id" = m."турнир_id" '
        'JOIN "сезоны" se ON se."id" = c."сезон_id" '
        'JOIN "команды" t1 ON t1."id" = m."команда1_id" '
        'JOIN "команды" t2 ON t2."id" = m."команда2_id" '
        'WHERE m."стадия" = \'финал\'' + where + ' ORDER BY se."id"', params)
    for _, r in finals.iterrows():
        if r["пенальти1"] is not None and not pd.isna(r["пенальти1"]):
            winner = r["к1"] if r["пенальти1"] > r["пенальти2"] else r["к2"]
        elif r["голы1"] == r["голы2"] and r["итог"] in ("1", "2"):
            winner = r["к1"] if r["итог"] == "1" else r["к2"]
        else:
            winner = r["к1"] if r["голы1"] > r["голы2"] else r["к2"]
        rows.append({"Сезон": r["сезон"], "Турнир": r["турнир"],
                     "Категория": r["турнир"], "Победитель": winner})

    if not rows:
        st.info("Нет данных")
        return
    hist = pd.DataFrame(rows)
    # известные категории в устойчивом порядке; новые турниры (кубки)
    # подхватываются автоматически в конец списка
    cats = [c for c in ("Группа A", "Группа B", "Группа C", "Группа D", "Кубок лиги",
                        "Лига чемпионов", "Турнир десятилетия", "Лига наций",
                        "Чемпионат мира")
            if c in set(hist["Категория"])]
    cats += sorted(set(hist["Категория"]) - set(cats))

    counts = hist.groupby(["Победитель", "Категория"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=cats, fill_value=0)
    counts["Всего"] = counts.sum(axis=1)
    counts = counts.sort_values(["Всего"], ascending=False).reset_index()

    leader = counts.iloc[0]
    m1, m2 = st.columns(2)
    m1.metric("Самый титулованный", leader["Победитель"], f"{int(leader['Всего'])} титулов")
    m2.metric("Сборных с титулами", len(counts))

    st.subheader("Сводка по титулам")
    st.dataframe(counts.rename(columns={"Победитель": "Команда"}), hide_index=True,
                 use_container_width=True)

    st.subheader("История по сезонам")
    # по всем турнирам отдельно (A 1, А2, B, C 1, C 2, кубки), чтобы не терять никого
    cup_cols = [t for t in ("Кубок лиги", "Лига чемпионов", "Турнир десятилетия",
                            "Лига наций", "Чемпионат мира")
                if t in set(hist["Турнир"])]
    cup_cols += [t for t in hist.loc[~hist["Категория"].str.startswith("Группа"),
                                     "Турнир"] if t not in cup_cols]
    tourn_cols = list(dict.fromkeys(
        hist.loc[hist["Категория"].str.startswith("Группа"), "Турнир"])) + cup_cols
    pivot = hist.pivot_table(index="Сезон", columns="Турнир",
                             values="Победитель", aggfunc="first")
    pivot = pivot.reindex(columns=tourn_cols)
    st.dataframe(pivot.reset_index(), hide_index=True, use_container_width=True)


def page_ratings():
    st.title("⭐ Рейтинги")
    st.caption("Оценки игроков за матч — ведутся со Второго турнира десятилетия. "
               "Оценка ставится только за заметный матч: полевому и вратарю "
               "8.0–10.0, защитнику 7.0–10.0.")
    season_id = season_filter()

    cond, params = "", []
    if season_id:
        cond = ' WHERE "сезон_id" = ?'
        params = [season_id]

    df = q('SELECT "Сезон", "Турнир", "Стадия", "№", "Игрок", "Команда", "Рейтинг", '
           '"Команда1" к1, "Голы1" г1, "Голы2" г2, "Команда2" к2 '
           'FROM "рейтинги_матчей"' + cond + ' ORDER BY "Рейтинг" DESC, "сезон_id", "№"',
           params)
    if df.empty:
        st.info("Оценок пока нет — появятся со Второго турнира десятилетия")
        return

    def _match(r):
        score = f'{int(r["г1"])}:{int(r["г2"])}'
        return f'{r["к1"]} {score} {r["к2"]}'

    st.subheader("Лучшие оценки")
    top = df.head(20).copy()
    top["Матч"] = [_match(r) for _, r in top.iterrows()]
    top["Рейтинг"] = top["Рейтинг"].map("{:.1f}".format)
    st.dataframe(top[["Сезон", "Турнир", "Стадия", "Матч", "Игрок", "Команда",
                      "Рейтинг"]],
                 hide_index=True, use_container_width=True,
                 height=38 + 35 * min(len(top), 12))

    st.subheader("По среднему рейтингу")
    lead = (df.groupby(["Игрок", "Команда"], as_index=False)
              .agg(**{"Средний рейтинг": ("Рейтинг", "mean"),
                      "Оценок": ("Рейтинг", "size"),
                      "Лучшая": ("Рейтинг", "max")})
              .sort_values(["Средний рейтинг", "Оценок"], ascending=False)
              .reset_index(drop=True))
    lead["Средний рейтинг"] = lead["Средний рейтинг"].map("{:.2f}".format)
    lead["Лучшая"] = lead["Лучшая"].map("{:.1f}".format)
    c1, c2 = st.columns([3, 2])
    with c1:
        st.dataframe(lead, hide_index=True, use_container_width=True,
                     height=38 + 35 * min(len(lead), 12))
    with c2:
        st.bar_chart(lead.set_index("Игрок")["Средний рейтинг"].astype(float),
                     horizontal=True, height=420)

    st.subheader("Все оценки одним списком")
    allr = df.copy()
    allr["Матч"] = [_match(r) for _, r in allr.iterrows()]
    allr["Рейтинг"] = allr["Рейтинг"].map("{:.1f}".format)
    st.dataframe(allr[["Сезон", "Турнир", "Стадия", "№", "Матч", "Игрок", "Команда",
                       "Рейтинг"]],
                 hide_index=True, use_container_width=True, height=420)


def page_squads():
    st.title("👥 Составы")
    st.caption("Игроки каждой сборной по позициям. Игроки нового сезона "
               "появляются после внесения сезона и пересборки базы.")
    df = q(
        'SELECT k."название" "Команда", p."имя" "Игрок", p."позиция" "Поз" '
        'FROM "игроки" p JOIN "команды" k ON k."id" = p."команда_id" '
        'ORDER BY k."название", p."имя"')
    if df.empty:
        st.info("В базе нет игроков")
        return
    team = st.selectbox("Сборная", sorted(df["Команда"].unique()))
    sub = df[df["Команда"] == team]
    st.caption(f"Игроков в базе: {len(sub)}")
    cols = st.columns(4)
    for i, (pos, label) in enumerate((("ВРТ", "🧤 ВРТ"), ("ЗАЩ", "🛡️ ЗАЩ"),
                                      ("ПЗ", "🎯 ПЗ"), ("НАП", "⚽ НАП"))):
        names = list(sub[sub["Поз"] == pos]["Игрок"])
        with cols[i]:
            st.markdown(f"**{label} ({len(names)})**")
            for n in names:
                st.markdown(f"· {n}")
    no_pos = list(sub[sub["Поз"].isna()]["Игрок"])
    if no_pos:
        st.markdown("**Без позиции:** " + ", ".join(no_pos))


# ---------------------------------------------------------------- время голов

# интервалы по 15 минут — те же, что в представлении «время_голов»
GOAL_INTERVALS = ["0–15", "15–30", "30–45", "45–60", "60–75", "75–90"]


def _by_intervals(goals):
    """Голы с минутой → ряд «интервал → число голов» (все шесть интервалов)."""
    counts = goals["Интервал"].value_counts()
    return pd.Series({iv: int(counts.get(iv, 0)) for iv in GOAL_INTERVALS})


def _interval_table(goals, by, order):
    """Голы с минутой → таблица: строка — интервал, колонка — значение столбца by."""
    table = pd.DataFrame({v: _by_intervals(goals[goals[by] == v]) for v in order})
    table.index.name = "Интервал"
    return table


def page_goal_times():
    users = q('SELECT "имя" FROM "участники" ORDER BY "id"')["имя"].tolist()
    st.title("⏱️ Время голов")
    st.caption("По каким интервалам по 15 минут забивают "
               f"{', '.join(users)} и сборные. Интервал — по минуте на часах матча: "
               "гол на 15-й минуте относится к 15–30, добавленное время (90+) — к 75–90.")
    season_id = season_filter()
    comp_id = tournament_filter(season_id)

    def cond(season_col, comp_col):
        parts = []
        if season_id:
            parts.append(f"{season_col} = ?")
        if comp_id:
            parts.append(f"{comp_col} = ?")
        return ("WHERE " + " AND ".join(parts)) if parts else ""

    params = [x for x in (season_id, comp_id) if x]
    goals = q('SELECT * FROM "время_голов" ' + cond('"сезон_id"', '"турнир_id"') +
              ' ORDER BY "сезон_id", "турнир_id", "Матч", "Минута" NULLS LAST, "id"', params)
    timed = goals[goals["Минута"].notna()]
    n_matches = int(q('SELECT COUNT(*) n FROM "матчи" m '
                      'JOIN "турниры" c ON c."id" = m."турнир_id" '
                      + cond('c."сезон_id"', 'c."id"'), params)["n"].iloc[0])
    st.caption(f"Минуты голов записаны в {timed['Матч'].nunique()} матчах из {n_matches} "
               f"({_plural_gol(len(timed))} из {len(goals)}) — остальные матчи "
               "в статистику не входят")
    if timed.empty:
        st.info("По выбранным фильтрам нет голов с минутами")
        return

    st.subheader(f"⚔️ {' — '.join(users)}")
    who = st.radio("Чьи голы", ["Забитые", "Пропущенные"], horizontal=True,
                   label_visibility="collapsed")
    tab = _interval_table(timed, "Забил" if who == "Забитые" else "Пропустил", users)
    user_totals = tab.sum()
    peaks = tab.idxmax()
    verb = "забивает" if who == "Забитые" else "пропускает"
    cards = st.columns(len(users))
    for card, name in zip(cards, users):
        n = int(user_totals[name])
        if n:
            top = int(tab.loc[peaks[name], name])
            card.metric(f"{name} чаще {verb}", peaks[name])
            card.caption(f"{_plural_gol(top)} из {n} — {100 * top / n:.0f}%")
        else:
            card.metric(f"{name} чаще {verb}", "—")
            card.caption("нет таких голов с минутами")
    st.bar_chart(tab, stack=False, y_label="Голы")
    table = tab.copy()
    table["Всего"] = table[users].sum(axis=1)
    st.dataframe(table, use_container_width=True)

    st.subheader("🌐 Сборные")
    who_team = st.radio("Голы сборных", ["Забитые", "Пропущенные"], horizontal=True,
                        label_visibility="collapsed", key="team_goals")
    team_col = "Команда" if who_team == "Забитые" else "Соперник"
    team_order = timed[team_col].value_counts().index.tolist()
    teams = _interval_table(timed, team_col, team_order).T
    teams["Всего"] = teams[GOAL_INTERVALS].sum(axis=1)
    teams = teams.sort_values("Всего", ascending=False)
    teams["Пик"] = teams[GOAL_INTERVALS].idxmax(axis=1)
    teams.index.name = "Сборная"
    # sort=False: иначе Altair расставляет сборные по алфавиту — нужен порядок по числу голов
    st.bar_chart(teams[GOAL_INTERVALS], horizontal=True, x_label="Голы", sort=False)
    st.dataframe(teams, use_container_width=True)

    team = st.selectbox("Сборная", sorted(set(timed["Команда"]) | set(timed["Соперник"])))
    sub = timed[(timed["Команда"] == team) | (timed["Соперник"] == team)]
    sub = sub.assign(Сторона=["Забила" if t == team else "Пропустила"
                              for t in sub["Команда"]])
    detail = _interval_table(sub, "Сторона", ["Забила", "Пропустила"]).T
    detail["Всего"] = detail[GOAL_INTERVALS].sum(axis=1)
    st.dataframe(detail, use_container_width=True)

    with st.expander("Все голы с минутами"):
        st.dataframe(pd.DataFrame({
            "Сезон": timed["Сезон"], "Турнир": timed["Турнир"],
            "Матч": [f'{r["Команда1"]} {r["Голы1"]}:{r["Голы2"]} {r["Команда2"]}'
                     for _, r in timed.iterrows()],
            "Минута": timed["Минута"].astype(int),
            "Забил": [r["Игрок"] + (" (п)" if r["Пенальти"] else "")
                      + (" (АГ)" if r["Автогол"] else "") for _, r in timed.iterrows()],
            "Сборная": timed["Команда"],
        }), hide_index=True, use_container_width=True)


pg = st.navigation([
    st.Page(page_overview, title="Обзор", icon="🏆", url_path="overview",
            default=True),
    st.Page(page_titles, title="Титулы команд", icon="👑", url_path="titles"),
    st.Page(page_tables, title="Турнирные таблицы", icon="📊", url_path="tables"),
    st.Page(page_journey, title="Взлёты и падения", icon="🎢", url_path="journey"),
    st.Page(page_form, title="Форма", icon="📈", url_path="form"),
    st.Page(page_scorers, title="Бомбардиры", icon="⚽", url_path="scorers"),
    st.Page(page_cup_scorers, title="Бомбардиры кубков", icon="🥇",
            url_path="cup_scorers"),
    st.Page(page_records, title="Рекорды", icon="🏅", url_path="records"),
    st.Page(page_goal_times, title="Время голов", icon="⏱️", url_path="goal_times"),
    st.Page(page_ratings, title="Рейтинги", icon="⭐", url_path="ratings"),
    st.Page(page_matches, title="Матчи", icon="📅", url_path="matches"),
    st.Page(page_h2h, title="Противостояния", icon="🤝", url_path="h2h"),
    st.Page(page_rivals, title="Денис — Дима", icon="⚔️", url_path="denis-dima"),
    st.Page(page_users_teams, title="Команды игроков", icon="🎮",
            url_path="teams"),
    st.Page(page_players, title="Игроки", icon="👤", url_path="players"),
    st.Page(page_squads, title="Составы", icon="👥", url_path="squads"),
])
pg.run()
