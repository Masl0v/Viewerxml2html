#!/usr/bin/env python3
"""
Конвертер файлов обмена СЧФДОП / УПД (формат ФНС 5.xx) в HTML-бланк,
похожий на официальную печатную форму.

Использование:
    python3 upd_to_html.py входной_файл.xml [выходной_файл.html]

Если выходной файл не указан, HTML сохраняется рядом с XML с тем же именем.
"""
import sys
import re
from pathlib import Path
from xml.etree import ElementTree as ET


def detect_encoding(raw: bytes) -> str:
    m = re.search(rb'encoding=["\']([\w\-]+)["\']', raw[:200])
    if m:
        return m.group(1).decode("ascii")
    return "utf-8"


def strip_ns(root: ET.Element) -> ET.Element:
    """Убирает namespace-префиксы вида {urn:...} из тегов, чтобы искать элементы по простым именам."""
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def load_xml(path: Path) -> ET.Element:
    raw = path.read_bytes()
    enc = detect_encoding(raw)
    text = raw.decode(enc)
    root = ET.fromstring(text)
    return strip_ns(root)


def find(el, path):
    if el is None:
        return None
    return el.find(path)


def attr(el, name, default=""):
    if el is None:
        return default
    return el.get(name, default)


def text_or(el, default=""):
    if el is None or el.text is None:
        return default
    return el.text.strip()


def fio(el):
    if el is None:
        return ""
    parts = [el.get("Фамилия", ""), el.get("Имя", ""), el.get("Отчество", "")]
    return " ".join(p for p in parts if p)


def addr_str(adr):
    if adr is None:
        return ""
    parts = []
    idx = adr.get("Индекс")
    if idx:
        parts.append(idx)
    region = adr.get("НаимРегион")
    if region:
        parts.append(region)
    city = adr.get("Город")
    if city:
        parts.append(city + " г." if not city.endswith("г.") else city)
    nasel = adr.get("НаселПункт")
    if nasel and nasel != city:
        parts.append(nasel)
    ulitsa = adr.get("Улица")
    if ulitsa:
        parts.append(ulitsa)
    dom = adr.get("Дом")
    if dom:
        parts.append(dom)
    korp = adr.get("Корпус")
    if korp:
        parts.append(korp)
    kvart = adr.get("Кварт")
    if kvart:
        parts.append(kvart)
    return ", ".join(parts)


def bank_str(bank_rekv):
    if bank_rekv is None:
        return ""
    schet = bank_rekv.get("НомерСчета", "")
    sv_bank = find(bank_rekv, "СвБанк")
    if sv_bank is None:
        return f"Р/с {schet}" if schet else ""
    naim = sv_bank.get("НаимБанк", "")
    bik = sv_bank.get("БИК", "")
    kor = sv_bank.get("КорСчет", "")
    out = f"Р/с {schet} в {naim}" if schet else naim
    if bik:
        out += f", БИК {bik}"
    if kor:
        out += f", к/с {kor}"
    return out


def party_name(sv_sub):
    """СвПрод / СвПокуп -> имя контрагента (юрлицо или ИП)."""
    if sv_sub is None:
        return "", ""
    id_sv = find(sv_sub, "ИдСв")
    if id_sv is None:
        return "", ""
    ul = find(id_sv, "СвЮЛУч")
    if ul is not None:
        return ul.get("НаимОрг", ""), f'{ul.get("ИННЮЛ","")}/{ul.get("КПП","")}'
    ip = find(id_sv, "СвИП")
    if ip is not None:
        name = fio(find(ip, "ФИО"))
        inn = ip.get("ИННФЛ", "")
        return name, inn
    fl = find(id_sv, "СвФЛ")
    if fl is not None:
        name = fio(find(fl, "ФИО"))
        inn = fl.get("ИННФЛ", "")
        return name, inn
    return "", ""


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


SUPPORTED_FORMATS = (
    "УПД / счёт-фактура (СЧФДОП)",
    "акт сверки взаиморасчётов (АКТСВЕРОТП)",
    "счёт на оплату (CommerceML)",
)


def build_html(root: ET.Element) -> str:
    if root.tag == "КоммерческаяИнформация":
        return build_schet_html(root)

    doc = find(root, "Документ")
    if doc is None:
        raise ValueError(
            "Не найден узел <Документ> — неизвестный формат файла обмена.\n"
            "Поддерживаются: " + ", ".join(SUPPORTED_FORMATS) + "."
        )

    if find(doc, "СвСчФакт") is not None:
        return build_upd_html(doc)
    if find(doc, "СвДокКрАкт") is not None:
        return build_akt_sverki_html(doc)
    raise ValueError(
        "Неизвестный тип документа обмена.\n"
        "Поддерживаются: " + ", ".join(SUPPORTED_FORMATS) + "."
    )


def build_upd_html(doc: ET.Element) -> str:
    naim_dok = doc.get("НаимДокОпр", "Универсальный передаточный документ")
    sv_sf = find(doc, "СвСчФакт")
    numer = attr(sv_sf, "НомерДок")
    data_dok = attr(sv_sf, "ДатаДок")

    sv_prod = find(sv_sf, "СвПрод")
    prod_name, prod_inn_kpp = party_name(sv_prod)
    prod_addr = addr_str(find(sv_prod, "Адрес/АдрРФ"))
    prod_bank = bank_str(find(sv_prod, "БанкРекв"))
    prod_tel = text_or(find(sv_prod, "Контакт/Тлф"))
    prod_email = text_or(find(sv_prod, "Контакт/ЭлПочта"))

    sv_pokup = find(sv_sf, "СвПокуп")
    pokup_name, pokup_inn_kpp = party_name(sv_pokup)
    pokup_addr = addr_str(find(sv_pokup, "Адрес/АдрРФ"))
    pokup_bank = bank_str(find(sv_pokup, "БанкРекв"))
    pokup_tel = text_or(find(sv_pokup, "Контакт/Тлф"))
    pokup_email = text_or(find(sv_pokup, "Контакт/ЭлПочта"))

    valuta = find(sv_sf, "ДенИзм")
    valuta_str = f'{valuta.get("НаимОКВ","")}, код - {valuta.get("КодОКВ","")}' if valuta is not None else ""

    doc_otgr = find(sv_sf, "ДокПодтвОтгрНом")
    doc_otgr_str = ""
    if doc_otgr is not None:
        doc_otgr_str = f'{doc_otgr.get("РеквНаимДок","")}, № {doc_otgr.get("РеквНомерДок","")} от {doc_otgr.get("РеквДатаДок","")}'

    # Таблица товаров/услуг
    rows_html = []
    tabl = find(doc, "ТаблСчФакт")
    total_bez_nds = total_s_nds = total_kol = ""
    total_nal = ""
    if tabl is not None:
        for tov in tabl.findall("СведТов"):
            nom = tov.get("НомСтр", "")
            naim = tov.get("НаимТов", "")
            ed = tov.get("НаимЕдИзм", "")
            kol = tov.get("КолТов", "")
            cena = tov.get("ЦенаТов", "")
            st_bez = tov.get("СтТовБезНДС", "")
            akciz_el = find(tov, "Акциз/БезАкциз")
            akciz = text_or(akciz_el, "без акциза") if akciz_el is not None else find(tov, "Акциз")
            akciz_str = "без акциза"
            akciz_node = find(tov, "Акциз")
            if akciz_node is not None:
                bez = find(akciz_node, "БезАкциз")
                if bez is not None:
                    akciz_str = text_or(bez, "без акциза")
                else:
                    sum_akciz = find(akciz_node, "СумАкциз")
                    if sum_akciz is not None:
                        akciz_str = text_or(sum_akciz)
            nal_st = tov.get("НалСт", "")
            sum_nal_node = find(tov, "СумНал/СумНал")
            sum_nal = text_or(sum_nal_node, "")
            st_uch_nal = tov.get("СтТовУчНал", "")
            kod_tov = find(tov, "ДопСведТов")
            artikul = attr(kod_tov, "КодТов", "")
            rows_html.append(f"""
            <tr>
              <td>{esc(artikul)}</td>
              <td>{esc(nom)}</td>
              <td class="left">{esc(naim)}</td>
              <td>{esc(ed)}</td>
              <td>{esc(kol)}</td>
              <td>{esc(cena)}</td>
              <td>{esc(st_bez)}</td>
              <td>{esc(akciz_str)}</td>
              <td>{esc(nal_st)}</td>
              <td>{esc(sum_nal)}</td>
              <td>{esc(st_uch_nal)}</td>
            </tr>""")
        vsego = find(tabl, "ВсегоОпл")
        if vsego is not None:
            total_bez_nds = vsego.get("СтТовБезНДСВсего", "")
            total_s_nds = vsego.get("СтТовУчНалВсего", "")
            total_kol = vsego.get("КолНеттоВс", "")
            total_nal_node = find(vsego, "СумНалВсего/СумНал")
            total_nal = text_or(total_nal_node, "")

    # Передача/отгрузка
    sv_prod_per = find(doc, "СвПродПер/СвПер")
    sod_oper = attr(sv_prod_per, "СодОпер")
    vid_oper = attr(sv_prod_per, "ВидОпер")
    data_per = attr(sv_prod_per, "ДатаПер")
    osn_per = find(sv_prod_per, "ОснПер")
    osn_str = ""
    if osn_per is not None:
        osn_str = f'{osn_per.get("РеквНаимДок","")} № {osn_per.get("РеквНомерДок","")} от {osn_per.get("РеквДатаДок","")}'

    # Подписант
    podpisant = find(doc, "Подписант")
    podpisant_name = fio(find(podpisant, "ФИО")) if podpisant is not None else ""
    podpisant_doljn = attr(podpisant, "Должн")

    html = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>{esc(naim_dok)} № {esc(numer)} от {esc(data_dok)}</title>
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 12px; color: #111;
         max-width: 1100px; margin: 20px auto; padding: 0 12px; }}
  h1 {{ font-size: 16px; text-align: center; margin: 4px 0 12px; }}
  .top {{ display: flex; gap: 20px; }}
  .status-box {{ border: 1px solid #333; padding: 6px; width: 160px; font-size: 11px; flex: 0 0 auto; }}
  .status-box .num {{ font-size: 20px; text-align:center; border:1px solid #333; width:40px; margin:4px auto; }}
  .fields {{ flex: 1; }}
  .field {{ display: flex; margin-bottom: 3px; }}
  .field .label {{ flex: 0 0 260px; font-weight: bold; }}
  .field .value {{ flex: 1; border-bottom: 1px dotted #999; }}
  .field .code {{ flex: 0 0 30px; text-align: right; color:#555; }}
  table.items {{ border-collapse: collapse; width: 100%; margin-top: 16px; font-size: 11px; }}
  table.items th, table.items td {{ border: 1px solid #333; padding: 4px 6px; text-align: center; }}
  table.items td.left {{ text-align: left; }}
  table.items tfoot td {{ font-weight: bold; }}
  .sig-block {{ margin-top: 20px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .sig-block .col {{ }}
  .sig-line {{ margin: 10px 0; }}
  .sig-line .l {{ font-weight: bold; }}
  .muted {{ color: #666; font-size: 10px; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #1e1e1e; color: #eee; }}
    .status-box, table.items th, table.items td {{ border-color: #666; }}
    .field .value {{ border-bottom-color: #555; }}
  }}
</style>
</head>
<body>

<div class="top">
  <div class="status-box">
    <div>Универсальный передаточный документ</div>
    <div class="num">1</div>
    <div class="muted">1 – счет-фактура и передаточный документ (акт)<br>2 – передаточный документ (акт)</div>
  </div>
  <div class="fields">
    <h1>Счет-фактура № {esc(numer)} от {esc(data_dok)}</h1>

    <div class="field"><span class="label">Продавец</span><span class="value">{esc(prod_name)}</span></div>
    <div class="field"><span class="label">Адрес</span><span class="value">{esc(prod_addr)}</span></div>
    <div class="field"><span class="label">ИНН/КПП продавца</span><span class="value">{esc(prod_inn_kpp)}</span></div>
    <div class="field"><span class="label">Документ об отгрузке</span><span class="value">{esc(doc_otgr_str)}</span></div>

    <div class="field"><span class="label">Покупатель</span><span class="value">{esc(pokup_name)}</span></div>
    <div class="field"><span class="label">Адрес</span><span class="value">{esc(pokup_addr)}</span></div>
    <div class="field"><span class="label">ИНН/КПП покупателя</span><span class="value">{esc(pokup_inn_kpp)}</span></div>
    <div class="field"><span class="label">Валюта: наименование, код</span><span class="value">{esc(valuta_str)}</span></div>
  </div>
</div>

<table class="items">
  <thead>
    <tr>
      <th>Код товара</th>
      <th>№ п/п</th>
      <th>Наименование товара (работ, услуг)</th>
      <th>Ед. изм.</th>
      <th>Кол-во</th>
      <th>Цена</th>
      <th>Стоимость без налога</th>
      <th>В т.ч. акциз</th>
      <th>Ставка налога</th>
      <th>Сумма налога</th>
      <th>Стоимость с налогом</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows_html)}
  </tbody>
  <tfoot>
    <tr>
      <td colspan="4">Всего к оплате</td>
      <td>{esc(total_kol)}</td>
      <td></td>
      <td>{esc(total_bez_nds)}</td>
      <td>Х</td>
      <td></td>
      <td>{esc(total_nal)}</td>
      <td>{esc(total_s_nds)}</td>
    </tr>
  </tfoot>
</table>

<div class="sig-block">
  <div class="col">
    <h3>Продавец</h3>
    <div class="sig-line"><span class="l">Руководитель / уполном. лицо:</span> {esc(podpisant_doljn)} {esc(podpisant_name)}</div>
    <div class="sig-line"><span class="l">Основание передачи:</span> {esc(osn_str)}</div>
    <div class="sig-line"><span class="l">Вид операции:</span> {esc(vid_oper)}</div>
    <div class="sig-line"><span class="l">Дата отгрузки/передачи:</span> {esc(data_per)}</div>
    <div class="sig-line"><span class="l">Содержание операции:</span> {esc(sod_oper)}</div>
    <div class="sig-line"><span class="l">Банковские реквизиты:</span> {esc(prod_bank)}</div>
    <div class="sig-line"><span class="l">Телефон / эл. почта:</span> {esc(prod_tel)} / {esc(prod_email)}</div>
  </div>
  <div class="col">
    <h3>Покупатель</h3>
    <div class="sig-line"><span class="l">Банковские реквизиты:</span> {esc(pokup_bank)}</div>
    <div class="sig-line"><span class="l">Телефон / эл. почта:</span> {esc(pokup_tel)} / {esc(pokup_email)}</div>
  </div>
</div>

</body>
</html>
"""
    return html


def party_name_contact(sv_storona):
    """СвОтпр / СвПол -> (имя, ИНН, телефон, email)."""
    if sv_storona is None:
        return "", "", "", ""
    name, inn = party_name(sv_storona)
    kontakt = find(sv_storona, "Контакт")
    tel = attr(kontakt, "Тлф")
    email = attr(kontakt, "ЭлПочта")
    return name, inn, tel, email


def fmt_sum(s):
    if not s:
        return ""
    try:
        return f"{float(s):,.2f}".replace(",", " ")
    except ValueError:
        return s


def build_akt_sverki_html(doc: ET.Element) -> str:
    data_nach = doc.get("ДатаНачПер", "")
    data_ok = doc.get("ДатаОкПер", "")

    sv_dok = find(doc, "СвДокКрАкт")
    sv_otpr = find(sv_dok, "СвОтпр")
    sv_pol = find(sv_dok, "СвПол")

    otpr_name, otpr_inn, otpr_tel, otpr_email = party_name_contact(sv_otpr)
    pol_name, pol_inn, pol_tel, pol_email = party_name_contact(sv_pol)

    tabl = find(doc, "ТаблАкт")
    saldo_nach_deb = attr(tabl, "СальдоНачДеб", "0.00")
    saldo_nach_kr = attr(tabl, "СальдоНачКр", "0.00")
    oborot_deb = attr(tabl, "ОборотДеб", "0.00")
    oborot_kr = attr(tabl, "ОборотКр", "0.00")
    saldo_kon_deb = attr(tabl, "СальдоКонДеб", "0.00")
    saldo_kon_kr = attr(tabl, "СальдоКонКр", "0.00")

    rows_html = []
    if tabl is not None:
        dok_all = []
        for dog in tabl.findall("ДогСв"):
            dok_all.extend(dog.findall("ДокСв"))
        # если группировки по договорам нет, ищем ДокСв прямо в ТаблАкт
        if not dok_all:
            dok_all = tabl.findall(".//ДокСв")
        dok_all.sort(key=lambda d: int(attr(find(d, "СвОпер"), "НомСтр", "0") or 0))
        for dok in dok_all:
            naim_dok = dok.get("НаимДок", "")
            nom_dok = dok.get("НомДок", "")
            data_dok = dok.get("ДатаДок", "")
            oper = find(dok, "СвОпер")
            deb = attr(oper, "СумДебет", "")
            kr = attr(oper, "СумКредит", "")
            rows_html.append(f"""
            <tr>
              <td>{esc(data_dok)}</td>
              <td class="left">{esc(naim_dok)} № {esc(nom_dok)} от {esc(data_dok)}</td>
              <td>{esc(fmt_sum(deb))}</td>
              <td>{esc(fmt_sum(kr))}</td>
            </tr>""")

    try:
        deb_val = float(saldo_kon_deb or 0)
    except ValueError:
        deb_val = 0
    try:
        kr_val = float(saldo_kon_kr or 0)
    except ValueError:
        kr_val = 0

    if deb_val > 0:
        debt_str = f"задолженность в пользу {otpr_name} составляет {fmt_sum(saldo_kon_deb)} руб."
    elif kr_val > 0:
        debt_str = f"задолженность в пользу {pol_name} составляет {fmt_sum(saldo_kon_kr)} руб."
    else:
        debt_str = "взаимная задолженность отсутствует."

    html = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Акт сверки взаимных расчётов за период с {esc(data_nach)} по {esc(data_ok)}</title>
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 13px; color: #111;
         max-width: 900px; margin: 20px auto; padding: 0 12px; }}
  h1 {{ font-size: 16px; text-align: center; margin: 4px 0 2px; }}
  .subtitle {{ text-align: center; margin-bottom: 4px; }}
  .intro {{ margin: 12px 0; }}
  table.akt {{ border-collapse: collapse; width: 100%; margin-top: 12px; }}
  table.akt th, table.akt td {{ border: 1px solid #333; padding: 5px 8px; }}
  table.akt th {{ text-align: center; }}
  table.akt td.left {{ text-align: left; }}
  table.akt td:not(.left) {{ text-align: right; }}
  table.akt tr.total td {{ font-weight: bold; }}
  .final {{ margin-top: 16px; }}
  .sig-block {{ margin-top: 30px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .sig-line {{ margin: 16px 0 4px; border-bottom: 1px solid #333; }}
  .sig-caption {{ font-size: 10px; color: #666; display:flex; justify-content: space-between; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #1e1e1e; color: #eee; }}
    table.akt th, table.akt td {{ border-color: #666; }}
    .sig-line {{ border-bottom-color: #666; }}
  }}
</style>
</head>
<body>

<h1>Акт сверки взаимных расчётов</h1>
<div class="subtitle">за период c {esc(data_nach)} по {esc(data_ok)}</div>
<div class="subtitle">между {esc(otpr_name)} и {esc(pol_name)}</div>

<div class="intro">
Мы, нижеподписавшиеся, {esc(otpr_name)} ИНН {esc(otpr_inn)} с одной стороны, и {esc(pol_name)}
ИНН {esc(pol_inn)} с другой стороны, составили акт сверки в том, что состояние взаимных расчётов
по данным учёта следующее:
</div>

<table class="akt">
  <thead>
    <tr><th>Дата</th><th>Документ</th><th>Дебет</th><th>Кредит</th></tr>
  </thead>
  <tbody>
    <tr class="total"><td colspan="2">Сальдо начальное</td><td>{esc(fmt_sum(saldo_nach_deb))}</td><td>{esc(fmt_sum(saldo_nach_kr))}</td></tr>
    {"".join(rows_html)}
    <tr class="total"><td colspan="2">Обороты за период</td><td>{esc(fmt_sum(oborot_deb))}</td><td>{esc(fmt_sum(oborot_kr))}</td></tr>
    <tr class="total"><td colspan="2">Сальдо конечное</td><td>{esc(fmt_sum(saldo_kon_deb))}</td><td>{esc(fmt_sum(saldo_kon_kr))}</td></tr>
  </tbody>
</table>

<div class="final">По состоянию на {esc(data_ok)} {esc(debt_str)}</div>

<div class="sig-block">
  <div class="col">
    <div>{esc(otpr_name)}</div>
    <div class="sig-line"></div>
    <div class="sig-caption"><span>(должность)</span><span>(подпись)</span><span>(расшифровка подписи)</span></div>
    <div style="margin-top:10px;">Тел.: {esc(otpr_tel)} · Эл. почта: {esc(otpr_email)}</div>
  </div>
  <div class="col">
    <div>{esc(pol_name)}</div>
    <div class="sig-line"></div>
    <div class="sig-caption"><span>(должность)</span><span>(подпись)</span><span>(расшифровка подписи)</span></div>
    <div style="margin-top:10px;">Тел.: {esc(pol_tel)} · Эл. почта: {esc(pol_email)}</div>
  </div>
</div>

</body>
</html>
"""
    return html


_ONES_M = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_ONES_F = ["", "одна", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать",
          "пятнадцать", "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят",
         "семьдесят", "восемьдесят", "девяносто"]
_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот",
             "шестьсот", "семьсот", "восемьсот", "девятьсот"]


def _plural_ru(n, forms):
    n = abs(int(n))
    if 11 <= n % 100 <= 19:
        return forms[2]
    d = n % 10
    if d == 1:
        return forms[0]
    if 2 <= d <= 4:
        return forms[1]
    return forms[2]


def _three_digits_words(n, feminine=False):
    words = []
    h, rem = divmod(n, 100)
    if h:
        words.append(_HUNDREDS[h])
    if 10 <= rem < 20:
        words.append(_TEENS[rem - 10])
    else:
        t, o = divmod(rem, 10)
        if t:
            words.append(_TENS[t])
        if o:
            words.append((_ONES_F if feminine else _ONES_M)[o])
    return words


def num_to_words_ru(n: int) -> str:
    if n == 0:
        return "ноль"
    groups = []
    x = n
    while x > 0:
        x, rem = divmod(x, 1000)
        groups.append(rem)
    parts = []
    scale_names = {
        1: ("тысяча", "тысячи", "тысяч"),
        2: ("миллион", "миллиона", "миллионов"),
        3: ("миллиард", "миллиарда", "миллиардов"),
    }
    for i in range(len(groups) - 1, -1, -1):
        group = groups[i]
        if group == 0:
            continue
        parts.extend(_three_digits_words(group, feminine=(i == 1)))
        if i in scale_names:
            parts.append(_plural_ru(group, scale_names[i]))
    return " ".join(parts)


def sum_in_words_ru(amount) -> str:
    try:
        amount = round(float(amount) + 1e-9, 2)
    except (TypeError, ValueError):
        amount = 0.0
    rub = int(amount)
    kop = int(round((amount - rub) * 100))
    rub_words = num_to_words_ru(rub).capitalize()
    rub_label = _plural_ru(rub, ("рубль", "рубля", "рублей"))
    kop_label = _plural_ru(kop, ("копейка", "копейки", "копеек"))
    return f"{rub_words} {rub_label} {kop:02d} {kop_label}"


def fio_children(el) -> str:
    """ФИО, где Фамилия/Имя/Отчество — дочерние элементы (стиль CommerceML)."""
    if el is None:
        return ""
    parts = [text_or(find(el, "Фамилия")), text_or(find(el, "Имя")), text_or(find(el, "Отчество"))]
    return " ".join(p for p in parts if p)


def commerceml_party_name(k) -> str:
    if k is None:
        return ""
    for tag in ("ОфициальноеНаименование", "ПолноеНаименование", "Наименование"):
        el = find(k, tag)
        if el is not None and el.text and el.text.strip():
            return el.text.strip()
    fio_s = fio_children(k)
    return fio_s


def commerceml_phone(k) -> str:
    kontakty = find(k, "Контакты")
    if kontakty is None:
        return ""
    for kontakt in kontakty.findall("Контакт"):
        tip = text_or(find(kontakt, "Тип"))
        if "елефон" in tip:
            return text_or(find(kontakt, "Значение"))
    return ""


def commerceml_bank_str(k) -> str:
    if k is None:
        return ""
    schet_el = find(k, "РасчетныйСчет")
    if schet_el is None:
        rs = find(k, "РасчетныеСчета")
        if rs is not None:
            schet_el = find(rs, "РасчетныйСчет")
    if schet_el is None:
        return ""
    nomer = text_or(find(schet_el, "НомерСчета"))
    bank = find(schet_el, "Банк")
    if bank is None:
        return f"Р/с {nomer}" if nomer else ""
    naim = text_or(find(bank, "Наименование"))
    bik = text_or(find(bank, "БИК"))
    kor = text_or(find(bank, "СчетКорреспондентский"))
    out = f"Р/с {nomer} в {naim}" if nomer else naim
    if bik:
        out += f", БИК {bik}"
    if kor:
        out += f", к/с {kor}"
    return out


def get_contragent(doc, role):
    kontragenty = find(doc, "Контрагенты")
    if kontragenty is None:
        return None
    for k in kontragenty.findall("Контрагент"):
        if text_or(find(k, "Роль")) == role:
            return k
    return None


def fmt_date_iso(s: str) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s or "")
    if m:
        y, mo, d = m.groups()
        return f"{d}.{mo}.{y}"
    return s or ""


def build_schet_html(root: ET.Element) -> str:
    doc = find(root, "Документ")
    if doc is None:
        raise ValueError(
            "Не найден узел <Документ> в файле CommerceML.\n"
            "Поддерживаются: " + ", ".join(SUPPORTED_FORMATS) + "."
        )

    nomer = text_or(find(doc, "Номер"))
    data_str = fmt_date_iso(text_or(find(doc, "Дата")))
    hoz_op = text_or(find(doc, "ХозОперация"), "Счёт на оплату")

    seller = get_contragent(doc, "Продавец")
    buyer = get_contragent(doc, "Покупатель")

    seller_name = commerceml_party_name(seller)
    seller_inn = text_or(find(seller, "ИНН")) if seller is not None else ""
    seller_kpp = text_or(find(seller, "КПП")) if seller is not None else ""
    seller_addr = text_or(find(seller, "Адрес/Представление")) if seller is not None else ""
    seller_phone = commerceml_phone(seller) if seller is not None else ""
    seller_bank = commerceml_bank_str(seller)

    ruk_el = find(seller, "Руководитель") if seller is not None else None
    ruk_fio = fio_children(ruk_el)
    ruk_doljn = text_or(find(ruk_el, "Должность")) if ruk_el is not None else ""

    buyer_name = commerceml_party_name(buyer)
    buyer_inn = text_or(find(buyer, "ИНН")) if buyer is not None else ""
    buyer_kpp = text_or(find(buyer, "КПП")) if buyer is not None else ""
    buyer_addr = text_or(find(buyer, "Адрес/Представление")) if buyer is not None else ""

    # Товары/услуги
    tovary_el = find(doc, "Товары")
    items = tovary_el.findall("Товар") if tovary_el is not None else []
    rows_html = []
    for i, t in enumerate(items, 1):
        naim = text_or(find(t, "Наименование"))
        ed = attr(find(t, "БазоваяЕдиница"), "НаименованиеКраткое", "")
        cena = text_or(find(t, "ЦенаЗаЕдиницу"))
        kol = text_or(find(t, "Количество"))
        summ = text_or(find(t, "Сумма"))
        rows_html.append(f"""
        <tr>
          <td>{i}</td>
          <td class="left">{esc(naim)}</td>
          <td>{esc(kol)}</td>
          <td>{esc(ed)}</td>
          <td>{esc(fmt_sum(cena))}</td>
          <td>{esc(fmt_sum(summ))}</td>
        </tr>""")

    summa_total = text_or(find(doc, "Сумма"), "0")
    try:
        summa_val = float(summa_total or 0)
    except ValueError:
        summa_val = 0.0

    nalog_doc = find(doc, "Налоги/Налог")
    nalog_sum = text_or(find(nalog_doc, "Сумма"), "0") if nalog_doc is not None else "0"
    try:
        nalog_val = float(nalog_sum or 0)
    except ValueError:
        nalog_val = 0.0
    nds_line = f"в т.ч. НДС — {fmt_sum(nalog_sum)} руб." if nalog_val > 0 else "НДС не облагается"

    summa_words = sum_in_words_ru(summa_val)

    # Подписанты
    podpisanty_el = find(doc, "Подписанты")
    signers = podpisanty_el.findall("Подписант") if podpisanty_el is not None else []
    sig_html = []
    for s in signers:
        doljn = text_or(find(s, "Должность"), "Подписант")
        fio_s = fio_children(s)
        sig_html.append(f"""
        <div class="sig-line"></div>
        <div class="sig-caption"><span>{esc(doljn.capitalize())}</span><span>(подпись)</span><span>{esc(fio_s)}</span></div>""")
    if not sig_html:
        sig_html.append("""
        <div class="sig-line"></div>
        <div class="sig-caption"><span>Руководитель</span><span>(подпись)</span><span>(расшифровка подписи)</span></div>""")

    html = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>{esc(hoz_op)} № {esc(nomer)} от {esc(data_str)}</title>
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 13px; color: #111;
         max-width: 900px; margin: 20px auto; padding: 0 12px; }}
  h1 {{ font-size: 17px; margin: 16px 0 4px; }}
  .bank-box {{ border: 1px solid #333; padding: 8px 10px; font-size: 11px; }}
  .bank-box .row {{ display: flex; }}
  .bank-box .row .label {{ flex: 0 0 160px; color: #555; }}
  .parties {{ margin-top: 14px; }}
  .party {{ margin-bottom: 6px; }}
  .party b {{ }}
  table.items {{ border-collapse: collapse; width: 100%; margin-top: 14px; font-size: 12px; }}
  table.items th, table.items td {{ border: 1px solid #333; padding: 5px 8px; text-align: center; }}
  table.items td.left {{ text-align: left; }}
  table.items tfoot td {{ font-weight: bold; text-align: right; }}
  .totals {{ margin-top: 8px; }}
  .totals .words {{ font-weight: bold; margin-top: 4px; }}
  .sig-block {{ margin-top: 30px; }}
  .sig-line {{ margin: 20px 0 4px; border-bottom: 1px solid #333; width: 500px; }}
  .sig-caption {{ font-size: 10px; color: #666; display: flex; gap: 16px; width: 500px; justify-content: space-between; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #1e1e1e; color: #eee; }}
    .bank-box, table.items th, table.items td {{ border-color: #666; }}
    .sig-line {{ border-bottom-color: #666; }}
  }}
</style>
</head>
<body>

<div class="bank-box">
  <div class="row"><span class="label">Получатель</span><span>{esc(seller_name)}, ИНН {esc(seller_inn)}{f" КПП {esc(seller_kpp)}" if seller_kpp else ""}</span></div>
  <div class="row"><span class="label">Банковские реквизиты</span><span>{esc(seller_bank)}</span></div>
</div>

<h1>{esc(hoz_op)} № {esc(nomer)} от {esc(data_str)}</h1>

<div class="parties">
  <div class="party"><b>Поставщик:</b> {esc(seller_name)}, ИНН {esc(seller_inn)}{f"/КПП {esc(seller_kpp)}" if seller_kpp else ""}, {esc(seller_addr)}{f", тел. {esc(seller_phone)}" if seller_phone else ""}</div>
  <div class="party"><b>Покупатель:</b> {esc(buyer_name)}, ИНН {esc(buyer_inn)}{f"/КПП {esc(buyer_kpp)}" if buyer_kpp else ""}{f", {esc(buyer_addr)}" if buyer_addr else ""}</div>
</div>

<table class="items">
  <thead>
    <tr>
      <th>№</th>
      <th>Товар (работа, услуга)</th>
      <th>Кол-во</th>
      <th>Ед.</th>
      <th>Цена</th>
      <th>Сумма</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows_html)}
  </tbody>
  <tfoot>
    <tr><td colspan="5">Итого:</td><td>{esc(fmt_sum(summa_total))}</td></tr>
  </tfoot>
</table>

<div class="totals">
  <div>{esc(nds_line)}</div>
  <div>Всего наименований {len(items)}, на сумму {esc(fmt_sum(summa_total))} руб.</div>
  <div class="words">Сумма прописью: {esc(summa_words)}</div>
</div>

<div class="sig-block">
  {"".join(sig_html)}
</div>

</body>
</html>
"""
    return html


def main():
    if len(sys.argv) < 2:
        print("Использование: python3 upd_to_html.py входной_файл.xml [выходной_файл.html]")
        sys.exit(1)

    in_path = Path(sys.argv[1])
    if not in_path.exists():
        print(f"Файл не найден: {in_path}")
        sys.exit(1)

    if len(sys.argv) >= 3:
        out_path = Path(sys.argv[2])
    else:
        out_path = in_path.with_suffix(".html")

    try:
        root = load_xml(in_path)
        html = build_html(root)
    except ET.ParseError as e:
        print(f"Файл повреждён или это не XML: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Не удалось обработать файл: {e}", file=sys.stderr)
        sys.exit(1)

    out_path.write_text(html, encoding="utf-8")
    print(f"Готово: {out_path}")


if __name__ == "__main__":
    main()
