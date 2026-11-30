import calendar
import re
import unicodedata
import zlib
from datetime import date, datetime, timedelta
from html import escape

import pandas as pd
import streamlit as st

import data
import mailer

# =============================================================
# HELPER CALENDARIO (usati da Calendario e Prenotazioni)
# =============================================================

MESI = [
    "Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
    "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre",
]
GIORNI_SETT = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]

PALETTE = [
    "#1e88e5", "#e53935", "#43a047", "#8e24aa", "#fb8c00",
    "#00897b", "#c2185b", "#5e35b1", "#f9a825", "#546e7a",
]
GRIGIO = "#90a4ae"

CSS_CALENDARIO = """
<style>
table.vml-cal { width:100%; border-collapse:collapse;
    table-layout:fixed; font-size:.72rem; }
table.vml-cal th { padding:.3rem; text-align:center;
    font-weight:600; opacity:.7; font-size:.7rem; }
table.vml-cal td { border:1px solid rgba(128,128,128,.28);
    vertical-align:top; height:5.5rem; padding:.2rem; }
table.vml-cal td.vml-vuoto { background:rgba(128,128,128,.07);
    border-color:rgba(128,128,128,.14); }
table.vml-cal td.vml-oggi { outline:2px solid rgba(66,133,244,.7);
    outline-offset:-2px; }
.vml-num { font-weight:700; opacity:.6; margin-bottom:.15rem; }
.vml-chip { border-radius:3px; padding:.1rem .25rem; margin-bottom:.12rem;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
</style>
"""


def rgba(hex_colore: str, alpha: float) -> str:
    h = hex_colore.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def colori_per_coach(categories) -> dict:
    """Un colore per allenatore, stabile: dipende dall'elenco categorie."""
    return {
        c: PALETTE[i % len(PALETTE)]
        for i, c in enumerate(data.coach_list(categories))
    }


def navigatore_mese(prefix: str):
    """Barra ◀ Oggi ▶ con il mese condiviso fra le tab. Ritorna (anno, mese)."""
    if "cal_mese" not in st.session_state:
        _oggi = date.today()
        st.session_state["cal_mese"] = (_oggi.year, _oggi.month)

    n1, n2, n3, n4 = st.columns([1, 1, 4, 1])
    if n1.button("◀", key=f"{prefix}_prev", help="Mese precedente"):
        a, m = st.session_state["cal_mese"]
        st.session_state["cal_mese"] = (a - 1, 12) if m == 1 else (a, m - 1)
    if n2.button("Oggi", key=f"{prefix}_oggi"):
        _oggi = date.today()
        st.session_state["cal_mese"] = (_oggi.year, _oggi.month)
    if n4.button("▶", key=f"{prefix}_next", help="Mese successivo"):
        a, m = st.session_state["cal_mese"]
        st.session_state["cal_mese"] = (a + 1, 1) if m == 12 else (a, m + 1)

    anno, mese = st.session_state["cal_mese"]
    n3.markdown(
        f"<div style='text-align:center;font-weight:600;padding-top:.45rem'>"
        f"{MESI[mese - 1]} {anno}</div>",
        unsafe_allow_html=True,
    )
    return anno, mese


def disegna_griglia(anno: int, mese: int, per_giorno: dict) -> None:
    """per_giorno: {giorno: [(stato, colore, testo), ...]}.

    stato: 'pieno' (tinta piena e grassetto), 'chiuso' (barrato),
    qualsiasi altro valore = tinta tenue.
    """
    celle = []
    for settimana in calendar.monthcalendar(anno, mese):
        riga = []
        for giorno in settimana:
            if giorno == 0:
                riga.append("<td class='vml-vuoto'></td>")
                continue
            chips = "".join(
                "<div class='vml-chip' style='"
                f"border-left:3px solid {colore};"
                f"background:{rgba(colore, .30 if stato == 'pieno' else .10)};"
                + ("font-weight:600;" if stato == "pieno" else "")
                + ("opacity:.45;text-decoration:line-through;"
                   if stato == "chiuso" else "")
                + f"'>{testo}</div>"
                for stato, colore, testo in per_giorno.get(giorno, [])
            )
            oggi_cls = (
                " vml-oggi" if date(anno, mese, giorno) == date.today() else ""
            )
            riga.append(
                f"<td class='vml-cella{oggi_cls}'>"
                f"<div class='vml-num'>{giorno}</div>{chips}</td>"
            )
        celle.append("<tr>" + "".join(riga) + "</tr>")

    st.markdown(CSS_CALENDARIO, unsafe_allow_html=True)
    st.markdown(
        "<table class='vml-cal'><tr>"
        + "".join(
            f"<th>{g}</th>"
            for g in ("lun", "mar", "mer", "gio", "ven", "sab", "dom")
        )
        + "</tr>" + "".join(celle) + "</table>",
        unsafe_allow_html=True,
    )


def legenda_coach(colore_coach: dict) -> None:
    if not colore_coach:
        return
    legenda = " ".join(
        f"<span style='display:inline-block;width:.6rem;height:.6rem;"
        f"border-radius:50%;background:{colore};margin-right:.25rem'></span>"
        f"<span style='margin-right:.9rem'>{escape(c)}</span>"
        for c, colore in colore_coach.items()
    )
    st.markdown(
        f"<div style='font-size:.75rem;opacity:.85'>{legenda}</div>",
        unsafe_allow_html=True,
    )


st.title("🔒 Gestione")

if "admin_ok" not in st.session_state:
    st.session_state.admin_ok = False

if not st.session_state.admin_ok:
    pw = st.text_input("Password", type="password")
    if st.button("Entra"):
        if pw == st.secrets["admin_password"]:
            st.session_state.admin_ok = True
            st.rerun()
        else:
            st.error("Password errata.")
    st.stop()

if st.button("Aggiorna dati"):
    data.clear_all_caches()
    st.rerun()

categories = data.load_categories()
slots = data.load_slots()
bookings = data.load_bookings()

tab_pren, tab_cal, tab_tipi = st.tabs(
    ["Prenotazioni", "Calendario", "Categorie test"]
)

# =============================================================
# CALENDARIO
# =============================================================
with tab_cal:
    st.subheader("Apri nuovi slot")

    msg_slot = st.session_state.pop("msg_slot", None)
    if msg_slot:
        st.success(msg_slot)
    warn_slot = st.session_state.pop("warn_slot", None)
    if warn_slot:
        st.warning(warn_slot)

    if categories.empty:
        st.warning("Crea prima almeno una categoria di test.")
    else:
        def _label_cat_new(cid: str) -> str:
            r = categories[categories["category_id"] == cid].iloc[0]
            coach = f" · {r['coach']}" if str(r["coach"]).strip() else ""
            return (
                f"{r['name']}{coach} · {int(r['duration_min'])} min "
                f"· € {r['price_eur']:.0f}"
            )

        # fuori dal form: cambiando modalità si aggiornano i campi sotto
        modo_giorni = st.radio(
            "Come scegli i giorni",
            ["Giorni a scelta", "Intervallo e giorni della settimana"],
            horizontal=True,
            key="slot_modo",
        )

        if "slot_giorni" not in st.session_state:
            st.session_state["slot_giorni"] = []
        if "slot_pick" not in st.session_state:
            st.session_state["slot_pick"] = None

        def _aggiungi_o_togli_giorno():
            """Ogni data scelta nel calendario entra nell'elenco; se c'è già, esce."""
            d = st.session_state["slot_pick"]
            if d is None:
                return
            scelti = st.session_state["slot_giorni"]
            if d in scelti:
                scelti.remove(d)
            else:
                scelti.append(d)
                scelti.sort()
            st.session_state["slot_pick"] = None  # pronto per la data successiva

        if modo_giorni == "Giorni a scelta":
            st.date_input(
                "Aggiungi un giorno",
                min_value=date.today(),
                key="slot_pick",
                on_change=_aggiungi_o_togli_giorno,
                help="Ogni data che scegli si aggiunge all'elenco. "
                     "Sceglierla di nuovo la toglie.",
            )
            scelti_txt = st.session_state["slot_giorni"]
            g1, g2 = st.columns([5, 1])
            if scelti_txt:
                g1.markdown(
                    f"**{len(scelti_txt)} giorni selezionati:** "
                    + ", ".join(
                        f"{GIORNI_SETT[d.weekday()]} {d.strftime('%d/%m/%Y')}"
                        for d in scelti_txt
                    )
                )
                if g2.button("Svuota", key="slot_svuota", use_container_width=True):
                    st.session_state["slot_giorni"] = []
                    st.rerun()
            else:
                g1.caption("Nessun giorno selezionato: scegli le date dal calendario.")

        with st.form("nuovi_slot"):
            s_cat = st.selectbox(
                "Tipo di test",
                options=list(categories["category_id"]),
                format_func=_label_cat_new,
                key="slot_cat",
            )

            if modo_giorni != "Giorni a scelta":
                r1, r2 = st.columns(2)
                s_dal = r1.date_input("Dal", value=date.today(), key="slot_dal")
                s_al = r2.date_input(
                    "Al", value=date.today() + timedelta(weeks=4), key="slot_al"
                )
                s_wd = st.multiselect(
                    "Giorni della settimana",
                    options=list(range(7)),
                    default=[date.today().weekday()],
                    format_func=lambda i: GIORNI_SETT[i],
                    key="slot_wd",
                )

            s_times = st.text_input(
                "Orari (separati da virgola)",
                value="09:00, 10:30, 14:00",
                key="slot_times",
            )
            c1, c2 = st.columns(2)
            s_cap = c1.number_input(
                "Posti per slot", min_value=1, max_value=50, value=1, key="slot_cap"
            )
            s_note = c2.text_input("Nota interna (facoltativa)", key="slot_note")
            crea_slot = st.form_submit_button("Crea slot", type="primary")

        if crea_slot:
            errore_giorni = None
            if modo_giorni == "Giorni a scelta":
                giorni = [
                    d for d in st.session_state["slot_giorni"] if d >= date.today()
                ]
            elif s_al < s_dal:
                giorni = []
                errore_giorni = "La data «Al» è precedente alla data «Dal»."
            else:
                giorni = [
                    s_dal + timedelta(days=i)
                    for i in range((s_al - s_dal).days + 1)
                    if (s_dal + timedelta(days=i)).weekday() in s_wd
                ]
            if not giorni and not errore_giorni:
                errore_giorni = "Seleziona almeno un giorno."
            orari = []
            errore = None
            for raw in s_times.split(","):
                token = raw.strip()
                if not token:
                    continue
                try:
                    orari.append(datetime.strptime(token, "%H:%M").strftime("%H:%M"))
                except ValueError:
                    errore = token
                    break

            if errore_giorni:
                st.error(errore_giorni)
            elif errore:
                st.error(f"Orario non valido: «{errore}». Usa il formato HH:MM.")
            elif not orari:
                st.error("Inserisci almeno un orario.")
            else:
                candidati = [(d, t) for d in giorni for t in orari]
                ok, bloccati = data.check_new_slots(
                    candidati, s_cat, slots, categories, bookings
                )

                if ok:
                    righe = [
                        (d.isoformat(), t, s_cat, int(s_cap), s_note)
                        for d, t in ok
                    ]
                    ids = data.add_slots_bulk(righe)
                    st.session_state["msg_slot"] = (
                        f"{len(ids)} slot creati ({ids[0]} → {ids[-1]})."
                    )
                    st.session_state["slot_giorni"] = []
                if bloccati:
                    st.session_state["warn_slot"] = (
                        f"{len(bloccati)} slot non creati: si sovrappongono "
                        "a slot già prenotati.\n\n"
                        + "\n".join(
                            f"- {d.strftime('%d/%m/%Y')} ore {t}: {motivo}"
                            for d, t, motivo in bloccati
                        )
                    )
                st.rerun()

    st.divider()
    st.subheader("Slot in calendario")

    if slots.empty:
        st.info("Nessuno slot.")
    else:
        vista_slot = data.slots_with_category(slots, categories)
        taken = data.seats_taken(bookings)
        vista_slot = vista_slot.assign(
            prenotati=lambda d: d["slot_id"].map(taken).fillna(0).astype(int)
        )
        vista_slot = vista_slot.assign(
            liberi=lambda d: (d["capacity"] - d["prenotati"]).clip(lower=0)
        )
        bloccati_cal = data.blocked_slots(vista_slot, bookings)
        vista_slot["stato"] = [
            "prenotato" if p > 0 else ("bloccato" if s in bloccati_cal else "libero")
            for s, p in zip(vista_slot["slot_id"], vista_slot["prenotati"])
        ]
        vista_slot.loc[vista_slot["slot_id"].isin(bloccati_cal), "liberi"] = 0

        # ---------- filtro allenatore (vale per calendario ed elenco) ----------
        coach_cal = ["tutti"] + sorted(
            {str(c).strip() for c in vista_slot["coach"] if str(c).strip()}
        )
        filtro_coach_cal = st.selectbox(
            "Allenatore",
            options=coach_cal,
            format_func=lambda c: "Tutti gli allenatori" if c == "tutti" else c,
            key="cal_coach",
            disabled=len(coach_cal) < 3,
        )
        if filtro_coach_cal != "tutti":
            vista_slot = vista_slot[
                vista_slot["coach"].astype(str).str.strip() == filtro_coach_cal
            ]

        # ---------- vista calendario ----------
        st.markdown("**Vista calendario**")

        anno_cal, mese_cal = navigatore_mese("cal")
        colore_coach = colori_per_coach(categories)

        del_mese = vista_slot[
            vista_slot["date"].map(
                lambda d: d.year == anno_cal and d.month == mese_cal
            )
        ].sort_values(["date", "time"])

        per_giorno = {}
        for r in del_mese.itertuples(index=False):
            coach_txt = f" · {r.coach}" if str(r.coach).strip() else ""
            posti = "" if r.capacity == 1 else f" ({r.prenotati}/{r.capacity})"
            stato = (
                "pieno" if r.stato == "prenotato"
                else "chiuso" if r.stato == "bloccato" else "libero"
            )
            per_giorno.setdefault(r.date.day, []).append((
                stato,
                colore_coach.get(str(r.coach).strip(), GRIGIO),
                f"{r.time} {escape(str(r.name))}{escape(coach_txt)}{posti}",
            ))

        disegna_griglia(anno_cal, mese_cal, per_giorno)
        legenda_coach(colore_coach)
        st.caption(
            "Colore = allenatore · tinta piena e grassetto = prenotato · "
            "barrato = bloccato da una prenotazione sovrapposta — "
            f"{len(del_mese)} slot in {MESI[mese_cal - 1].lower()}"
        )

        # ---------- modifica / elimina (solo slot futuri) ----------
        st.divider()
        st.subheader("Modifica o elimina slot")

        vista_slot = vista_slot.sort_values(["date", "time"])
        futuri = vista_slot[vista_slot["date"] >= date.today()]

        if futuri.empty:
            st.info("Nessuno slot futuro.")
        else:
            st.caption("Spunta gli slot da modificare o eliminare (solo slot futuri).")
            tutti = st.checkbox("Seleziona tutti gli slot in elenco", key="slot_tutti")

            # la chiave cambia con le righe mostrate: le spunte non finiscono
            # sulle righe sbagliate quando cambi i giorni selezionati
            firma = zlib.crc32("|".join(futuri["slot_id"]).encode())
            tab_slot = pd.DataFrame({
                "seleziona": [tutti] * len(futuri),
                "slot": futuri["slot_id"].values,
                "giorno": [
                    f"{GIORNI_SETT[d.weekday()]} {d.strftime('%d/%m/%Y')}"
                    for d in futuri["date"]
                ],
                "ora": futuri["time"].values,
                "test": futuri["name"].values,
                "coach": futuri["coach"].values,
                "stato": futuri["stato"].values,
                "posti": [
                    f"{p}/{c}"
                    for p, c in zip(futuri["prenotati"], futuri["capacity"])
                ],
                "nota": futuri["note"].values,
            })
            mod_slot = st.data_editor(
                tab_slot,
                use_container_width=True,
                hide_index=True,
                key=f"ed_slot_{firma}_{tutti}",
                column_config={"seleziona": st.column_config.CheckboxColumn("✓")},
                disabled=[c for c in tab_slot.columns if c != "seleziona"],
            )
            scelti = list(mod_slot.loc[mod_slot["seleziona"], "slot"])
            sel_df = futuri[futuri["slot_id"].isin(scelti)]

            if sel_df.empty:
                st.caption("Spunta uno o più slot per modificarli o eliminarli.")
            else:
                prenotati_sel = sel_df[sel_df["prenotati"] > 0]
                da_mod = sel_df[sel_df["prenotati"] == 0]
                firma_sel = zlib.crc32("|".join(sel_df["slot_id"]).encode())

                azione = st.radio(
                    f"{len(sel_df)} slot selezionati",
                    ["✏️ Modifica", "🗑️ Elimina"],
                    horizontal=True,
                    key="slot_azione",
                )

                # ---------------- MODIFICA ----------------
                if azione == "✏️ Modifica":
                    if not prenotati_sel.empty:
                        st.info(
                            f"{len(prenotati_sel)} degli slot selezionati hanno già "
                            "una prenotazione e non vengono modificati. Per spostarli "
                            "annulla la prenotazione e reinseriscila, così il cliente "
                            "riceve le email corrette."
                        )
                    if da_mod.empty:
                        pass
                    elif categories.empty:
                        st.caption("Nessuna categoria disponibile.")
                    else:
                        ids_cat = list(categories["category_id"])
                        singolo = len(da_mod) == 1

                        with st.form(f"modifica_slot_{firma_sel}"):
                            if singolo:
                                r0 = da_mod.iloc[0]
                                st.caption(f"Modifichi {r0['slot_id']}.")
                                e1, e2 = st.columns(2)
                                e_date = e1.date_input(
                                    "Data", value=r0["date"], min_value=date.today(),
                                )
                                e_time = e2.text_input(
                                    "Ora (HH:MM)", value=str(r0["time"]),
                                )
                                e_cat = st.selectbox(
                                    "Tipo di test",
                                    options=ids_cat,
                                    index=(
                                        ids_cat.index(r0["category_id"])
                                        if r0["category_id"] in ids_cat else 0
                                    ),
                                    format_func=_label_cat_new,
                                )
                                e3, e4 = st.columns(2)
                                e_cap = e3.number_input(
                                    "Posti", min_value=1, max_value=50,
                                    value=int(r0["capacity"]),
                                )
                                e_note = e4.text_input(
                                    "Nota interna", value=str(r0["note"]),
                                )
                                e_shift = 0
                                cambia_nota = True
                            else:
                                st.caption(
                                    f"Modifichi {len(da_mod)} slot insieme: "
                                    "i campi lasciati così non cambiano."
                                )
                                e1, e2 = st.columns(2)
                                e_shift = e1.number_input(
                                    "Sposta di N giorni",
                                    min_value=-365, max_value=365, value=0,
                                    help="0 = stessa data · 7 = una settimana dopo "
                                         "· -1 = il giorno prima",
                                )
                                e_time = e2.text_input(
                                    "Nuova ora (HH:MM)", value="",
                                    placeholder="vuoto = non cambiare",
                                )
                                e_cat = st.selectbox(
                                    "Tipo di test",
                                    options=[""] + ids_cat,
                                    format_func=lambda c: (
                                        "— non cambiare —" if c == ""
                                        else _label_cat_new(c)
                                    ),
                                )
                                e3, e4 = st.columns(2)
                                e_cap = e3.number_input(
                                    "Posti", min_value=0, max_value=50, value=0,
                                    help="0 = non cambiare",
                                )
                                e_note = e4.text_input("Nuova nota interna", value="")
                                cambia_nota = st.checkbox(
                                    "Sostituisci la nota (anche lasciandola vuota)"
                                )
                                e_date = None
                            salva_slot = st.form_submit_button(
                                "Salva modifiche", type="primary"
                            )

                        if salva_slot:
                            errori = []
                            ora_new = None
                            if e_time.strip():
                                try:
                                    ora_new = datetime.strptime(
                                        e_time.strip(), "%H:%M"
                                    ).strftime("%H:%M")
                                except ValueError:
                                    errori.append(
                                        f"Orario non valido: «{e_time}». "
                                        "Usa il formato HH:MM."
                                    )
                            elif singolo:
                                errori.append("Inserisci l'ora.")

                            nuovi = []
                            if not errori:
                                for r in da_mod.itertuples(index=False):
                                    nuovi.append({
                                        "slot_id": r.slot_id,
                                        "date": (
                                            e_date if singolo
                                            else r.date + timedelta(days=int(e_shift))
                                        ),
                                        "time": ora_new or r.time,
                                        "category_id": e_cat or r.category_id,
                                        "capacity": int(e_cap) or int(r.capacity),
                                        "note": e_note if cambia_nota else str(r.note),
                                    })

                                altri = slots[~slots["slot_id"].isin(da_mod["slot_id"])]
                                for n in nuovi:
                                    quando = (
                                        f"{n['date'].strftime('%d/%m/%Y')} {n['time']}"
                                    )
                                    if n["date"] < date.today():
                                        errori.append(
                                            f"{n['slot_id']}: la nuova data "
                                            f"{n['date'].strftime('%d/%m/%Y')} "
                                            "è nel passato."
                                        )
                                        continue
                                    _, bl = data.check_new_slots(
                                        [(n["date"], n["time"])], n["category_id"],
                                        altri, categories, bookings,
                                    )
                                    if bl:
                                        errori.append(
                                            f"{n['slot_id']} ({quando}): {bl[0][2]}"
                                        )

                            if errori:
                                st.error(
                                    "Nessuna modifica salvata:\n\n"
                                    + "\n".join(f"- {e}" for e in errori)
                                )
                            else:
                                with st.spinner("Salvo..."):
                                    n_ok = sum(
                                        bool(data.update_slot(
                                            slot_id=n["slot_id"],
                                            date_str=n["date"].isoformat(),
                                            time_str=n["time"],
                                            category_id=n["category_id"],
                                            capacity=n["capacity"],
                                            note=n["note"],
                                        ))
                                        for n in nuovi
                                    )
                                st.session_state["msg_slot"] = f"{n_ok} slot aggiornati."
                                st.rerun()

                # ---------------- ELIMINA ----------------
                else:
                    if not prenotati_sel.empty:
                        st.warning(
                            f"{len(prenotati_sel)} degli slot selezionati hanno "
                            "prenotazioni: eliminandoli la prenotazione resta nel "
                            "foglio ma senza appuntamento. Meglio annullarle prima."
                        )
                    conferma = st.checkbox(
                        f"Confermo l'eliminazione di {len(sel_df)} slot",
                        key=f"slot_del_ok_{firma_sel}",
                    )
                    if st.button(
                        "Elimina slot selezionati", type="primary",
                        key="slot_del_btn", disabled=not conferma,
                    ):
                        with st.spinner("Elimino..."):
                            n_ok = sum(
                                bool(data.delete_slot(s)) for s in sel_df["slot_id"]
                            )
                        st.session_state["msg_slot"] = f"{n_ok} slot eliminati."
                        st.rerun()

        st.divider()
        st.markdown("**Elenco slot**")

        solo_futuri = st.checkbox("Solo slot futuri", value=True, key="slot_fut")
        elenco = (
            vista_slot[vista_slot["date"] >= date.today()]
            if solo_futuri else vista_slot
        )

        st.dataframe(
            elenco[[
                "slot_id", "date", "time", "name", "coach", "stato",
                "capacity", "prenotati", "liberi", "note",
            ]],
            use_container_width=True,
            hide_index=True,
        )

# =============================================================
# PRENOTAZIONI
# =============================================================
with tab_pren:
    # =========================================================
    # INSERIMENTO MANUALE (telefono, di persona, ecc.)
    # =========================================================
    msg_manuale = st.session_state.pop("msg_manuale", None)
    if msg_manuale:
        st.success(msg_manuale)
    warn_manuale = st.session_state.pop("warn_manuale", None)
    if warn_manuale:
        st.warning(warn_manuale)

    with st.expander("➕ Inserisci una prenotazione a mano"):
        if categories.empty:
            st.warning("Crea prima almeno una categoria di test.")
        else:
            def _label_cat_man(cid: str) -> str:
                r = categories[categories["category_id"] == cid].iloc[0]
                coach = f" · {r['coach']}" if str(r["coach"]).strip() else ""
                return (
                    f"{r['name']}{coach} · {int(r['duration_min'])} min "
                    f"· € {r['price_eur']:.0f}"
                )

            # fuori dal form: cambiando categoria si aggiornano i valori sotto
            m_cat = st.selectbox(
                "Tipo di test",
                options=list(categories["category_id"]),
                format_func=_label_cat_man,
                key="man_cat",
            )
            cat_man = categories[categories["category_id"] == m_cat].iloc[0]

            with st.form(f"prenotazione_manuale_{m_cat}"):
                f1, f2, f3 = st.columns(3)
                m_date = f1.date_input("Data", value=date.today(), key="man_date")
                m_time = f2.text_input("Ora (HH:MM)", value="09:00", key="man_time")
                m_price = f3.number_input(
                    "Prezzo €", min_value=0.0,
                    value=float(cat_man["price_eur"]), step=5.0, key="man_price",
                )

                g1, g2 = st.columns(2)
                m_name = g1.text_input("Nome e cognome", key="man_name")
                m_email = g2.text_input("Email", key="man_email")

                h1, h2 = st.columns(2)
                m_phone = h1.text_input("Telefono", key="man_phone")
                m_note = h2.text_input(
                    "Nota interna (facoltativa)", key="man_note",
                    placeholder="es. prenotata al telefono",
                )

                m_mail = st.checkbox(
                    "Invia email di conferma al cliente e notifica al lab",
                    value=True, key="man_mail",
                )
                m_incassata = st.checkbox(
                    "Già incassata (registra il prezzo qui sopra come incasso)",
                    key="man_incassata",
                )
                st.caption(
                    f"Allenatore: {cat_man['coach'] or '—'} · "
                    f"durata {int(cat_man['duration_min'])} min · "
                    f"{cat_man['location']}"
                )
                crea_man = st.form_submit_button(
                    "Crea prenotazione", type="primary"
                )

            if crea_man:
                cifre_man = re.sub(r"\D", "", m_phone)
                # ripulisce copia-incolla: ＠ larghe, caratteri invisibili, mailto:, <>
                _testo_mail = unicodedata.normalize("NFKC", m_email)
                _testo_mail = re.sub(r"[\u200b-\u200d\u2060\ufeff]", "", _testo_mail)
                _trovata = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _testo_mail)
                email_man = _trovata.group(0).lower() if _trovata else ""
                try:
                    ora_man = datetime.strptime(
                        m_time.strip(), "%H:%M"
                    ).strftime("%H:%M")
                except ValueError:
                    ora_man = None

                if not m_name.strip():
                    st.error("Inserisci nome e cognome.")
                elif not email_man:
                    st.error(
                        f"Indirizzo email non valido: {m_email!r}. "
                        "Prova a riscriverlo a mano invece di incollarlo."
                    )
                elif len(cifre_man) < 8:
                    st.error("Inserisci un numero di telefono valido.")
                elif ora_man is None:
                    st.error(f"Orario non valido: «{m_time}». Usa il formato HH:MM.")
                else:
                    ok_man, bloccati_man = data.check_new_slots(
                        [(m_date, ora_man)], m_cat, slots, categories, bookings
                    )
                    if bloccati_man:
                        st.error(
                            "Prenotazione non creata: "
                            + bloccati_man[0][2]
                        )
                    else:
                        with st.spinner("Registro..."):
                            sid = data.add_slots_bulk([(
                                m_date.isoformat(), ora_man, m_cat, 1,
                                m_note.strip() or "inserita a mano",
                            )])[0]
                            ref_man = data.add_booking(
                                sid, m_name, email_man, m_phone
                            )
                            if m_incassata:
                                data.mark_paid_bulk({ref_man: float(m_price)})

                            errori_man = {}
                            if m_mail:
                                errori_man = mailer.send_booking_emails(
                                    to=email_man,
                                    name=m_name.strip(),
                                    title=cat_man["name"],
                                    date_str=m_date.strftime("%d/%m/%Y"),
                                    time_str=ora_man,
                                    ref=ref_man,
                                    coach=cat_man["coach"],
                                    location=cat_man["location"],
                                    duration_min=int(cat_man["duration_min"] or 0),
                                    price_eur=float(m_price),
                                    # se è già incassata non serve il link di pagamento
                                    payment_link=(
                                        "" if m_incassata
                                        else cat_man["payment_link"]
                                    ),
                                    description=cat_man["description"],
                                    phone=m_phone.strip(),
                                )

                        st.session_state["msg_manuale"] = (
                            f"Prenotazione {ref_man} creata su slot {sid} — "
                            f"{cat_man['name']}, {m_date.strftime('%d/%m/%Y')} "
                            f"alle {ora_man}."
                            + (f" Incassata € {float(m_price):,.2f}."
                               if m_incassata else "")
                        )
                        if errori_man:
                            st.session_state["warn_manuale"] = (
                                "Prenotazione registrata, ma alcune email non "
                                "sono partite: "
                                + "; ".join(
                                    f"{k} — {v}" for k, v in errori_man.items()
                                )
                            )
                        st.rerun()

    st.divider()

    if bookings.empty:
        st.info("Nessuna prenotazione.")
    else:
        base = data.slots_with_category(slots, categories)
        merged = bookings.merge(base, on="slot_id", how="left")
        merged["date"] = pd.to_datetime(merged["date"], errors="coerce")
        merged = merged.sort_values(["date", "time", "timestamp"], na_position="last")
        merged = merged.rename(columns={"name_x": "cliente", "name_y": "test"})
        merged["price_eur"] = merged["price_eur"].fillna(0.0)

        # incassato: se non indicato (prenotazioni vecchie) vale il listino
        merged["incassato"] = merged["amount_paid"].where(
            merged["amount_paid"].notna(), merged["price_eur"]
        )
        merged.loc[merged["paid"] != "si", "incassato"] = 0.0
        merged["rimborsato"] = merged["amount_refunded"].fillna(0.0)
        merged["coach"] = merged["coach"].fillna("")

        # ---------- filtro allenatore (vale per tutta la scheda) ----------
        coach_pren = ["tutti"] + sorted(
            {str(c).strip() for c in merged["coach"] if str(c).strip()}
        )
        filtro_coach_pren = st.selectbox(
            "Allenatore",
            options=coach_pren,
            format_func=lambda c: "Tutti gli allenatori" if c == "tutti" else c,
            key="pren_coach",
            disabled=len(coach_pren) < 3,
        )
        if filtro_coach_pren != "tutti":
            merged = merged[
                merged["coach"].astype(str).str.strip() == filtro_coach_pren
            ]

        active = merged[~merged["status"].isin(data.INACTIVE_STATUSES)]
        da_incassare = active[active["paid"] != "si"]
        incassate = active[active["paid"] == "si"]
        rimborsate = merged[merged["status"] == "refunded"]
        oggi = pd.Timestamp(date.today())

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Confermate", len(active))
        c2.metric("Annullate", int((merged["status"] == "cancelled").sum()))
        c3.metric("Rimborsate", len(rimborsate))
        c4.metric(
            "Future",
            int((active["date"] >= oggi).sum()) if not active.empty else 0,
        )

        # ---------- vista calendario ----------
        st.divider()
        st.markdown("**Vista calendario**")

        anno_pren, mese_pren = navigatore_mese("pren")
        colore_coach_pren = colori_per_coach(categories)

        pren_mese = merged[
            merged["date"].notna()
            & merged["date"].map(
                lambda d: d.year == anno_pren and d.month == mese_pren
                if pd.notna(d) else False
            )
        ].sort_values(["date", "time"])

        per_giorno_pren = {}
        for r in pren_mese.itertuples(index=False):
            if r.status in data.INACTIVE_STATUSES:
                stato = "chiuso"
            elif r.paid == "si":
                stato = "pieno"
            else:
                stato = "aperto"
            etichetta = f"{r.time} {escape(str(r.cliente))}"
            if str(r.test).strip():
                etichetta += f" · {escape(str(r.test))}"
            per_giorno_pren.setdefault(r.date.day, []).append((
                stato,
                colore_coach_pren.get(str(r.coach).strip(), GRIGIO),
                etichetta,
            ))

        disegna_griglia(anno_pren, mese_pren, per_giorno_pren)
        legenda_coach(colore_coach_pren)
        st.caption(
            "Colore = allenatore · tinta piena e grassetto = incassata · "
            "barrato = annullata o rimborsata — "
            f"{len(pren_mese)} prenotazioni in {MESI[mese_pren - 1].lower()}"
        )

        def _giorni(serie) -> list[str]:
            return [d.strftime("%d/%m/%Y") if pd.notna(d) else "" for d in serie]

        def _base(df: pd.DataFrame) -> dict:
            return {
                "codice": df["booking_id"].values,
                "giorno": _giorni(df["date"]),
                "ora": df["time"].fillna("").values,
                "cliente": df["cliente"].fillna("").values,
                "test": df["test"].fillna("").values,
                "coach": df["coach"].fillna("").values,
            }

        _euro = {"format": "€ %.2f"}

        # =========================================================
        # PAGAMENTI
        # =========================================================
        # Termini e condizioni: cancellazione oltre 144 h → buono 100%,
        # tra 72 e 144 h → buono 50%, sotto 72 h → nessun rimborso.
        PERC_PARZIALE = 0.5

        st.divider()
        st.subheader("Pagamenti")

        msg = st.session_state.pop("msg_pagamenti", None)
        if msg:
            st.success(msg)

        tot_da_incassare = float(da_incassare["price_eur"].sum())
        tot_incassato = float(merged.loc[merged["paid"] == "si", "incassato"].sum())
        tot_rimborsato = float(rimborsate["rimborsato"].sum())

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Da incassare", f"€ {tot_da_incassare:,.2f}")
        m2.metric("Incassato", f"€ {tot_incassato:,.2f}")
        m3.metric("Rimborsato", f"€ {tot_rimborsato:,.2f}")
        m4.metric("Netto", f"€ {tot_incassato - tot_rimborsato:,.2f}")

        def _tabella_selezionabile(df: pd.DataFrame, key: str, importi: dict) -> list:
            """Tabella con checkbox di selezione; ritorna i codici selezionati."""
            tab = pd.DataFrame({
                "seleziona": [False] * len(df),
                **_base(df),
                **{nome: valori for nome, valori in importi.items()},
            })
            mod = st.data_editor(
                tab,
                use_container_width=True,
                hide_index=True,
                key=key,
                column_config={
                    "seleziona": st.column_config.CheckboxColumn("✓"),
                    **{
                        nome: st.column_config.NumberColumn(nome.capitalize(), **_euro)
                        for nome in importi
                    },
                },
                disabled=[c for c in tab.columns if c != "seleziona"],
            )
            return [str(c).upper() for c in mod.loc[mod["seleziona"], "codice"]]

        # ---------- da incassare ----------
        st.markdown(f"**Da incassare ({len(da_incassare)})**")

        if da_incassare.empty:
            st.success("Tutto incassato.")
        else:
            scelti_da = _tabella_selezionabile(
                da_incassare, "ed_da_incassare",
                {"listino": da_incassare["price_eur"].values},
            )
            listino_di = {
                str(b).upper(): float(p)
                for b, p in zip(da_incassare["booking_id"], da_incassare["price_eur"])
            }

            diverso = st.checkbox(
                "L'importo incassato è diverso da quello a schermo",
                key="chk_importo_diverso",
            )
            importo_diverso = None
            if diverso:
                if len(scelti_da) == 1:
                    importo_diverso = st.number_input(
                        f"Importo incassato per {scelti_da[0]} (€)",
                        min_value=0.0,
                        value=listino_di[scelti_da[0]],
                        step=1.0,
                        key=f"imp_diverso_{scelti_da[0]}",
                    )
                else:
                    st.caption(
                        "Seleziona una sola prenotazione per indicare un importo diverso."
                    )

            pronto = bool(scelti_da) and (not diverso or importo_diverso is not None)

            b1, b2 = st.columns([1, 3])
            if b1.button(
                "Segna come incassate", type="primary",
                key="btn_incassa", disabled=not pronto,
            ):
                if diverso:
                    importi = {scelti_da[0]: importo_diverso}
                else:
                    importi = {c: listino_di[c] for c in scelti_da}
                n = data.mark_paid_bulk(importi)
                st.session_state["msg_pagamenti"] = (
                    f"{n} prenotazioni segnate come incassate "
                    f"(€ {sum(importi.values()):,.2f})."
                )
                st.rerun()
            if scelti_da:
                totale = (
                    importo_diverso if importo_diverso is not None
                    else sum(listino_di[c] for c in scelti_da)
                )
                b2.caption(f"{len(scelti_da)} selezionate · € {totale:,.2f}")

        # ---------- incassate ----------
        st.markdown(f"**Incassate ({len(incassate)})**")

        if incassate.empty:
            st.caption("Nessun incasso registrato.")
        else:
            scelti_inc = _tabella_selezionabile(
                incassate, "ed_incassate",
                {
                    "listino": incassate["price_eur"].values,
                    "incassato": incassate["incassato"].values,
                },
            )
            incassato_di = {
                str(b).upper(): float(v)
                for b, v in zip(incassate["booking_id"], incassate["incassato"])
            }

            if scelti_inc:
                tot = sum(incassato_di[c] for c in scelti_inc)
                st.caption(
                    f"{len(scelti_inc)} selezionate · incassato € {tot:,.2f} · "
                    f"integrale (100%) € {tot:,.2f} · "
                    f"parziale ({PERC_PARZIALE:.0%}) € {tot * PERC_PARZIALE:,.2f}"
                )

            ok_rimb = st.checkbox(
                "Confermo il rimborso delle prenotazioni selezionate",
                key="chk_rimborso",
            )

            b1, b2, b3 = st.columns(3)
            if b1.button(
                "Togli dagli incassati", key="btn_togli_incassati",
                disabled=not scelti_inc,
            ):
                n = data.unmark_paid_bulk(scelti_inc)
                st.session_state["msg_pagamenti"] = (
                    f"{n} prenotazioni riportate fra quelle da incassare."
                )
                st.rerun()
            if b2.button(
                "Rimborso integrale", key="btn_rimb_integrale",
                disabled=not (scelti_inc and ok_rimb),
            ):
                rimborsi = {c: incassato_di[c] for c in scelti_inc}
                n = data.refund_bulk(rimborsi)
                st.session_state["msg_pagamenti"] = (
                    f"{n} rimborsi integrali registrati "
                    f"(€ {sum(rimborsi.values()):,.2f}). "
                    "Gli slot sono di nuovo prenotabili."
                )
                st.rerun()
            if b3.button(
                "Rimborso parziale", key="btn_rimb_parziale",
                disabled=not (scelti_inc and ok_rimb),
            ):
                rimborsi = {
                    c: round(incassato_di[c] * PERC_PARZIALE, 2) for c in scelti_inc
                }
                n = data.refund_bulk(rimborsi)
                st.session_state["msg_pagamenti"] = (
                    f"{n} rimborsi parziali ({PERC_PARZIALE:.0%}) registrati "
                    f"(€ {sum(rimborsi.values()):,.2f}). "
                    "Gli slot sono di nuovo prenotabili."
                )
                st.rerun()

        # ---------- rimborsate ----------
        st.markdown(f"**Rimborsate ({len(rimborsate)})**")

        if rimborsate.empty:
            st.caption("Nessun rimborso.")
        else:
            tipo = [
                "Integrale" if rb >= inc - 0.005 else "Parziale"
                for rb, inc in zip(rimborsate["rimborsato"], rimborsate["incassato"])
            ]
            st.dataframe(
                pd.DataFrame({
                    **_base(rimborsate),
                    "email": rimborsate["email"].fillna("").values,
                    "tipo": tipo,
                    "incassato": rimborsate["incassato"].values,
                    "rimborsato": rimborsate["rimborsato"].values,
                    "trattenuto": (
                        rimborsate["incassato"] - rimborsate["rimborsato"]
                    ).values,
                }),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "incassato": st.column_config.NumberColumn("Incassato", **_euro),
                    "rimborsato": st.column_config.NumberColumn("Rimborsato", **_euro),
                    "trattenuto": st.column_config.NumberColumn("Trattenuto", **_euro),
                },
            )

        # =========================================================
        # ELENCO COMPLETO
        # =========================================================
        st.divider()
        st.subheader("Tutte le prenotazioni")

        colonne = [
            c for c in [
                "booking_id", "date", "time", "test", "coach", "cliente",
                "email", "phone", "status", "paid", "price_eur",
                "incassato", "rimborsato", "timestamp",
            ] if c in merged.columns
        ]
        tabella = merged[colonne].copy()
        tabella["status"] = tabella["status"].map(
            lambda s: data.STATUS_LABELS.get(s, s)
        )
        st.dataframe(tabella, use_container_width=True, hide_index=True)
        st.download_button(
            "Scarica prenotazioni CSV",
            tabella.to_csv(index=False).encode("utf-8"),
            file_name=f"prenotazioni_{date.today().isoformat()}.csv",
            mime="text/csv",
            key="dl_pren",
        )

        # =========================================================
        # ANNULLAMENTO
        # =========================================================
        st.divider()
        with st.expander("✖️ Annulla una prenotazione"):
            if active.empty:
                st.info("Niente da annullare.")
            else:
                def _label_pren(bid: str) -> str:
                    r = active[active["booking_id"] == bid].iloc[0]
                    giorno = (
                        r["date"].strftime("%d/%m/%Y") if pd.notna(r["date"]) else "—"
                    )
                    return f"{bid} · {r['cliente']} · {giorno} {r['time']}"

                code = st.selectbox(
                    "Prenotazione",
                    options=list(active["booking_id"]),
                    format_func=_label_pren,
                    key="pren_sel",
                )
                avvisa = st.checkbox(
                    "Invia email di annullamento", value=True, key="pren_avvisa"
                )
                if st.button("Annulla", type="primary", key="pren_btn"):
                    row = merged[merged["booking_id"] == code]
                    if data.cancel_booking(code):
                        st.success(f"{code} annullata.")
                        if avvisa and not row.empty:
                            r = row.iloc[0]
                            try:
                                mailer.send_cancellation(
                                    to=r["email"],
                                    name=r.get("cliente", ""),
                                    title=r.get("test", ""),
                                    date_str=(
                                        r["date"].strftime("%d/%m/%Y")
                                        if pd.notna(r.get("date")) else ""
                                    ),
                                    time_str=r.get("time", ""),
                                )
                            except Exception:
                                st.warning("Annullata, ma l'email non è partita.")
                        st.rerun()
                    else:
                        st.error("Codice non trovato.")

# =============================================================
# CATEGORIE TEST
# =============================================================
with tab_tipi:
    st.subheader("Crea una categoria di test")
    st.caption(
        "Definisci una volta nome, allenatore, luogo, durata, prezzo e link di "
        "pagamento; poi apri gli slot nel calendario scegliendo la categoria."
    )

    coaches = data.coach_list(categories)

    with st.form("nuovo_tipo"):
        t_name = st.text_input("Nome", placeholder="es. Test cardiopolmonare (CPET)")
        t_coach = st.text_input(
            "Allenatore",
            placeholder="Nome e cognome",
            help=(
                "Allenatori già inseriti: " + ", ".join(coaches)
                if coaches else "Il primo allenatore che inserisci"
            ),
        )
        t_location = st.text_input("Luogo", value=data.DEFAULT_LOCATION)
        c1, c2 = st.columns(2)
        t_duration = c1.number_input(
            "Durata (minuti)", min_value=5, max_value=480, value=60, step=5
        )
        t_price = c2.number_input(
            "Prezzo €", min_value=0.0, value=120.0, step=5.0
        )
        t_link = st.text_input(
            "Link di pagamento dell'allenatore",
            placeholder="https://buy.stripe.com/...",
        )
        t_desc = st.text_area(
            "Descrizione (facoltativa)",
            placeholder="Cosa portare, come presentarsi, a chi è rivolto...",
        )
        crea = st.form_submit_button("Crea categoria", type="primary")

    if crea:
        link = t_link.strip() or data.payment_link_for_coach(categories, t_coach)
        if not t_name.strip():
            st.error("Il nome è obbligatorio.")
        elif not t_coach.strip():
            st.error("L'allenatore è obbligatorio.")
        elif link and not link.startswith("http"):
            st.error("Il link di pagamento deve iniziare con http.")
        else:
            cid = data.add_category(
                name=t_name,
                coach=t_coach,
                location=t_location,
                duration_min=int(t_duration),
                price_eur=float(t_price),
                payment_link=link,
                description=t_desc,
            )
            st.success(f"Categoria {cid} creata.")
            if not t_link.strip() and link:
                st.caption(f"Ho riusato il link già noto per {t_coach.strip()}.")
            st.rerun()

    st.divider()
    st.subheader("Categorie esistenti")

    if categories.empty:
        st.info("Nessuna categoria. Creane una qui sopra per iniziare.")
    else:
        st.dataframe(categories, use_container_width=True, hide_index=True)

        def _label_cat(cid: str) -> str:
            r = categories[categories["category_id"] == cid].iloc[0]
            coach = f" · {r['coach']}" if str(r["coach"]).strip() else ""
            return f"{cid} · {r['name']}{coach}"

        with st.expander("✏️ Modifica o elimina una categoria"):
            st.markdown("**Modifica**")
            cid_sel = st.selectbox(
                "Categoria",
                options=list(categories["category_id"]),
                format_func=_label_cat,
                key="cat_edit_sel",
            )
            row = categories[categories["category_id"] == cid_sel].iloc[0]

            k = cid_sel  # chiavi diverse per ogni categoria: i campi si ricaricano
            with st.form(f"modifica_tipo_{k}"):
                e_name = st.text_input("Nome", value=row["name"], key=f"cat_e_name_{k}")
                e_coach = st.text_input(
                    "Allenatore", value=row["coach"], key=f"cat_e_coach_{k}"
                )
                e_location = st.text_input(
                    "Luogo",
                    value=row["location"] or data.DEFAULT_LOCATION,
                    key=f"cat_e_location_{k}",
                )
                d1, d2 = st.columns(2)
                e_duration = d1.number_input(
                    "Durata (minuti)", min_value=5, max_value=480,
                    value=int(row["duration_min"]) or 60, step=5, key=f"cat_e_dur_{k}",
                )
                e_price = d2.number_input(
                    "Prezzo €", min_value=0.0, value=float(row["price_eur"]),
                    step=5.0, key=f"cat_e_price_{k}",
                )
                e_link = st.text_input(
                    "Link di pagamento dell'allenatore",
                    value=row["payment_link"], key=f"cat_e_link_{k}",
                )
                e_desc = st.text_area(
                    "Descrizione", value=row["description"], key=f"cat_e_desc_{k}"
                )
                salva = st.form_submit_button("Salva modifiche")

            if salva:
                if not e_coach.strip():
                    st.error("L'allenatore è obbligatorio.")
                elif data.update_category(
                    category_id=cid_sel,
                    name=e_name,
                    coach=e_coach,
                    location=e_location,
                    duration_min=int(e_duration),
                    price_eur=float(e_price),
                    payment_link=e_link,
                    description=e_desc,
                ):
                    st.success("Categoria aggiornata.")
                    st.caption(
                        "La modifica vale subito per tutti gli slot di questa "
                        "categoria, anche quelli già pubblicati."
                    )
                    st.rerun()
                else:
                    st.error("Categoria non trovata.")

            st.divider()
            st.markdown("**Elimina**")
            cid_del = st.selectbox(
                "Categoria da eliminare",
                options=list(categories["category_id"]),
                format_func=_label_cat,
                key="cat_del_sel",
            )
            ok_del = st.checkbox("Confermo", key="cat_del_ok")
            if st.button("Elimina categoria", key="cat_del_btn") and ok_del:
                if data.delete_category(cid_del):
                    st.success(f"{cid_del} eliminata.")
                    st.rerun()
                else:
                    st.error("Categoria non trovata.")