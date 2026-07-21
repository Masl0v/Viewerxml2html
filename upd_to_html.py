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


def load_xml(path: Path) -> ET.Element:
    raw = path.read_bytes()
    enc = detect_encoding(raw)
    text = raw.decode(enc)
    return ET.fromstring(text)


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


def build_html(root: ET.Element) -> str:
    doc = find(root, "Документ")
    if doc is None:
        raise ValueError("Не найден узел <Документ> — неизвестный формат файла обмена")

    if find(doc, "СвСчФакт") is not None:
        return build_upd_html(doc)
    if find(doc, "СвДокКрАкт") is not None:
        return build_akt_sverki_html(doc)
    raise ValueError(
        "Неизвестный тип документа обмена — поддерживаются СЧФДОП/УПД "
        "(счёт-фактура) и АКТСВЕРОТП (акт сверки взаиморасчётов)"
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

    root = load_xml(in_path)
    html = build_html(root)
    out_path.write_text(html, encoding="utf-8")
    print(f"Готово: {out_path}")


if __name__ == "__main__":
    main()
