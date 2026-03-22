import requests
from bs4 import BeautifulSoup
import time
import pandas as pd
import re
from urllib.parse import urljoin

# ----------------------------- КОНФИГУРАЦИЯ -----------------------------
BASE_URL = "https://vuzopedia.ru"

BACHELOR_CODES = ['01.03.01', '01.03.02', '01.03.04', '09.03.04']
MASTER_CODES   = ['01.04.01', '01.04.02', '01.04.04', '09.04.04']
ALL_CODES = BACHELOR_CODES + MASTER_CODES

COLUMN_MAP = {
    '09.03.04': 'Бакалавриат_ПИ',
    '01.03.02': 'Бакалавриат_ПМИ',
    '01.03.01': 'Бакалавриат_ФМ',
    '01.03.04': 'Бакалавриат_ФПМ',
    '09.04.04': 'Магистратура_ПИ',
    '01.04.02': 'Магистратура_ПМИ',
    '01.04.01': 'Магистратура_ФМ',
    '01.04.04': 'Магистратура_ФПМ',
}

ORDERED_COLUMNS = [
    'Бакалавриат_ПИ', 'Бакалавриат_ПМИ', 'Бакалавриат_ФМ', 'Бакалавриат_ФПМ',
    'Магистратура_ПИ', 'Магистратура_ПМИ', 'Магистратура_ФМ', 'Магистратура_ФПМ'
]

# ----------------------------- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ -----------------------------
def clean_text(text):
    """
    Очищает текст от специальных символов (иконок и прочего мусора),
    оставляя только буквы (русские/английские), цифры, пробелы и базовые знаки препинания.
    """
    # Разрешённые символы: буквы любых алфавитов (включая русские), цифры, пробелы,
    # дефис, точка, запятая, скобки, кавычки, апостроф, знак номера, амперсанд (может встречаться)
    # Удаляем всё, что не входит в этот набор
    cleaned = re.sub(r'[^\w\s\-.,()\"\'«»&]', '', text, flags=re.UNICODE)
    return cleaned.strip()

# ----------------------------- ФУНКЦИИ ДЛЯ ЗАПРОСОВ -----------------------------
def get_headers():
    return {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
    }

def fetch_page(url, session=None):
    headers = get_headers()
    try:
        if session:
            response = session.get(url, headers=headers, timeout=20)
        else:
            response = requests.get(url, headers=headers, timeout=20)
        response.raise_for_status()
        response.encoding = 'utf-8'
        print(f"  ✅ Загружена: {url}")
        return response
    except Exception as e:
        print(f"  ❌ Ошибка загрузки {url}: {e}")
        return None

# ----------------------------- ПОЛУЧЕНИЕ ССЫЛОК НА СПЕЦИАЛЬНОСТИ (С ПЕРЕБОРОМ БУКВ) -----------------------------
def get_specialty_urls_for_level(level_url, session):
    letters = [chr(ord('А') + i) for i in range(32)] + ['Ё']
    code_to_url = {}
    for letter in letters:
        url = f"{level_url}?firtlett={letter}"
        print(f"  Загрузка для буквы {letter}: {url}")
        response = fetch_page(url, session)
        if not response:
            continue
        soup = BeautifulSoup(response.text, 'html.parser')
        for elem in soup.find_all(['div', 'p', 'span']):
            text = elem.get_text()
            match = re.search(r'\b(\d{2}\.\d{2}\.\d{2})\b', text)
            if not match:
                continue
            code = match.group(1)
            if code in code_to_url:
                continue
            link = elem.find('a', href=re.compile(r'/spec/\d+'))
            if not link:
                parent = elem.find_parent()
                while parent and not link:
                    link = parent.find('a', href=re.compile(r'/spec/\d+'))
                    parent = parent.find_parent()
            if link:
                spec_url = urljoin(BASE_URL, link['href'])
                spec_url = re.sub(r'/target$', '', spec_url)
                code_to_url[code] = spec_url
                print(f"    Найдена специальность: {code} -> {spec_url}")
        time.sleep(1)
    return code_to_url

# ----------------------------- СБОР ВУЗОВ ПО СПЕЦИАЛЬНОСТИ -----------------------------
def get_vuz_list_for_specialty(spec_url, session):
    response = fetch_page(spec_url, session)
    if not response:
        return []
    soup = BeautifulSoup(response.text, 'html.parser')
    full_div = soup.find('div', id='full')
    if full_div:
        vuz_links = full_div.find_all('a', class_='linknap')
    else:
        short_div = soup.find('div', id='short')
        if short_div:
            vuz_links = short_div.find_all('a', class_='linknap')
        else:
            return []
    vuz_list = []
    for a in vuz_links:
        name = a.text.strip()
        href = a.get('href')
        if not href:
            continue
        match = re.match(r'(/vuz/\d+)', href)
        if match:
            base_url = match.group(1)
            vuz_list.append({'name': name, 'url': urljoin(BASE_URL, base_url)})
    return vuz_list

# ----------------------------- ПОЛУЧЕНИЕ ПОЛНОГО НАЗВАНИЯ ВУЗА С ОЧИСТКОЙ -----------------------------
def get_full_university_name(vuz_url, session):
    response = fetch_page(vuz_url, session)
    if not response:
        return None
    soup = BeautifulSoup(response.text, 'html.parser')
    h1 = soup.find('h1')
    if h1:
        raw_text = h1.get_text()
        cleaned = clean_text(raw_text)
        if cleaned:
            return cleaned
    title = soup.find('title')
    if title:
        raw_text = title.text.strip()
        if raw_text.startswith('Вуз:'):
            raw_text = raw_text[4:].strip()
        cleaned = clean_text(raw_text)
        if cleaned:
            return cleaned
    return None

# ----------------------------- ОСНОВНАЯ ПРОГРАММА -----------------------------
def main():
    session = requests.Session()
    session.headers.update(get_headers())

    print("Шаг 1: Сбор ссылок на специальности...")
    bachelor_url = urljoin(BASE_URL, "/napravlenia/bakalavriat")
    master_url   = urljoin(BASE_URL, "/napravlenia/magistratura")

    bachelor_specs = get_specialty_urls_for_level(bachelor_url, session)
    master_specs   = get_specialty_urls_for_level(master_url, session)

    all_specs = {}
    for code, url in bachelor_specs.items():
        if code in BACHELOR_CODES:
            all_specs[code] = url
    for code, url in master_specs.items():
        if code in MASTER_CODES:
            all_specs[code] = url

    print(f"Найдены следующие специальности из списка:")
    for code, url in all_specs.items():
        print(f"  {code} -> {url}")

    if not all_specs:
        print("Не найдено ни одной подходящей специальности.")
        return

    print("\nШаг 2: Сбор вузов по специальностям...")
    vuz_by_code = {}
    for code, spec_url in all_specs.items():
        print(f"\nОбработка {code}: {spec_url}")
        vuz_list = get_vuz_list_for_specialty(spec_url, session)
        vuz_by_code[code] = vuz_list
        print(f"  Найдено вузов: {len(vuz_list)}")
        time.sleep(2)

    all_vuz = {}
    for code, vuz_list in vuz_by_code.items():
        for vuz in vuz_list:
            url = vuz['url']
            if url not in all_vuz:
                all_vuz[url] = {'name': vuz['name'], 'url': url}

    print(f"\nВсего уникальных вузов: {len(all_vuz)}")

    print("\nШаг 3: Получение полных названий вузов...")
    for idx, (vuz_url, vuz_info) in enumerate(all_vuz.items(), 1):
        print(f"  [{idx}/{len(all_vuz)}] Загрузка страницы {vuz_url}")
        full_name = get_full_university_name(vuz_url, session)
        if full_name:
            vuz_info['name'] = full_name
        time.sleep(1)

    results = []
    for vuz_url, vuz_info in all_vuz.items():
        row = {
            'Наименование ВУЗа': vuz_info['name'],
            'Ссылка': vuz_url
        }
        for code, col_name in COLUMN_MAP.items():
            vuz_list_for_code = vuz_by_code.get(code, [])
            present = any(vuz['url'] == vuz_url for vuz in vuz_list_for_code)
            row[col_name] = 'Есть' if present else 'Нет'
        results.append(row)

    df = pd.DataFrame(results)
    df = df[['Наименование ВУЗа', 'Ссылка'] + ORDERED_COLUMNS]
    df = df.sort_values('Наименование ВУЗа').reset_index(drop=True)

    print("\n" + "="*60)
    print("ИТОГОВАЯ ТАБЛИЦА (первые 20 строк):")
    print(df.head(20).to_string(index=False))

    output = 'vuzopedia_by_specialties_fullnames.xlsx'
    df.to_excel(output, index=False)
    print(f"\n✅ Полный результат сохранён в файл: {output}")

if __name__ == '__main__':
    main()