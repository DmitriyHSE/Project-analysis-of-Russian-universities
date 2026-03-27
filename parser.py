import requests
from bs4 import BeautifulSoup
import time
import json
import re
from urllib.parse import urljoin
from pathlib import Path
from datetime import datetime

BASE_URL = "https://vuzopedia.ru"
SAVE_FILE = "vuzopedia_data.json"
PROGRESS_FILE = "progress.json"
DELAY_SPEC = 1.5
DELAY_VUZ = 0.5
DELAY_LETTER = 1

def get_headers():
    return {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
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
        return response
    except Exception as e:
        return None

def get_all_specs_for_level(level_url, session, level_name, progress, errors):
    """
    Собирает все специальности уровня (бакалавриат/магистратура/специалитет).
    Возвращает список словарей с информацией о специальностях.
    """
    letters = [chr(ord('А') + i) for i in range(32)] + ['Ё']
    new_specs = []
    for letter in letters:
        url = f"{level_url}?firtlett={letter}"
        print(f"  Загрузка {level_name} буква {letter}: {url}")
        response = fetch_page(url, session)
        if not response:
            errors.append({
                'type': 'spec_list',
                'url': url,
                'level': level_name,
                'letter': letter,
                'error': 'Не удалось загрузить страницу'
            })
            continue
        soup = BeautifulSoup(response.text, 'html.parser')
        # Ищем все элементы, которые могут содержать код специальности
        for elem in soup.find_all(['div', 'p', 'span']):
            text = elem.get_text()
            match = re.search(r'\b(\d{2}\.\d{2}\.\d{2})\b', text)
            if not match:
                continue
            code = match.group(1)
            # Пропускаем, если уже есть в progress (обработанные) или уже в new_specs
            if any(spec['code'] == code for spec in progress.get('specs', [])) or \
               any(spec['code'] == code for spec in new_specs):
                continue
            # Ищем ссылку на /spec/...
            link = elem.find('a', href=re.compile(r'/spec/\d+'))
            if not link:
                parent = elem.find_parent()
                while parent and not link:
                    link = parent.find('a', href=re.compile(r'/spec/\d+'))
                    parent = parent.find_parent()
            if link:
                spec_url = urljoin(BASE_URL, link['href'])
                spec_url = re.sub(r'/target$', '', spec_url)
                name = link.text.strip()
                new_specs.append({
                    'code': code,
                    'name': name,
                    'url': spec_url,
                    'level': level_name
                })
                print(f"    Найдена специальность: {code} - {name}")
        time.sleep(DELAY_LETTER)
    return new_specs

def get_vuz_urls_for_spec(spec_url, session, errors):
    response = fetch_page(spec_url, session)
    if not response:
        errors.append({
            'type': 'spec_page',
            'url': spec_url,
            'error': 'Не удалось загрузить страницу специальности'
        })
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
    vuz_urls = []
    for a in vuz_links:
        href = a.get('href')
        if not href:
            continue
        match = re.match(r'(/vuz/\d+)', href)
        if match:
            base_url = match.group(1)
            vuz_urls.append(urljoin(BASE_URL, base_url))
    return vuz_urls

def get_full_university_name(vuz_url, session, errors):
    response = fetch_page(vuz_url, session)
    if not response:
        errors.append({
            'type': 'vuz_page',
            'url': vuz_url,
            'error': 'Не удалось загрузить страницу вуза'
        })
        return None
    soup = BeautifulSoup(response.text, 'html.parser')
    h1 = soup.find('h1')
    if h1:
        return h1.text.strip()
    title = soup.find('title')
    if title:
        raw = title.text.strip()
        if raw.startswith('Вуз:'):
            raw = raw[4:].strip()
        return raw
    return None

def load_progress():
    if Path(PROGRESS_FILE).exists():
        with open(PROGRESS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        'specs': [],           # список уже обработанных специальностей (с полными данными)
        'universities': {},    # словарь url -> название
        'errors': []           # список ошибок
    }

def save_progress(progress):
    with open(PROGRESS_FILE, 'w', encoding='utf-8') as f:
        json.dump(progress, f, ensure_ascii=False, indent=2)

def save_final_data(progress):
    # Сохраняем итоговые данные в формате, ожидаемом GUI
    data = {
        'directions': progress['specs'],
        'universities': progress['universities']
    }
    with open(SAVE_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def main():
    session = requests.Session()
    session.headers.update(get_headers())

    # Загружаем прогресс
    progress = load_progress()
    print(f"Загружено прогресса: {len(progress['specs'])} специальностей, {len(progress['universities'])} вузов, {len(progress['errors'])} ошибок.")

    # Сбор всех направлений (бакалавриат, магистратура, специалитет)
    levels = [
        ('/napravlenia/bakalavriat', 'bakalavriat'),
        ('/napravlenia/magistratura', 'magistratura'),
        ('/napravlenia/specialitet', 'specialitet')
    ]

    # Сначала получаем все возможные специальности (без деталей), чтобы иметь полный список
    # Мы будем собирать их заново, но пропускать уже обработанные
    all_specs_candidates = []  # временный список
    for level_path, level_name in levels:
        print(f"\n=== Сбор направлений: {level_name} ===")
        level_url = urljoin(BASE_URL, level_path)
        new_candidates = get_all_specs_for_level(level_url, session, level_name, progress, progress['errors'])
        all_specs_candidates.extend(new_candidates)

    print(f"\nВсего найдено новых направлений (кандидатов): {len(all_specs_candidates)}")

    # Теперь обрабатываем каждое новое направление
    for spec in all_specs_candidates:
        # Пропускаем, если уже есть в прогрессе
        if any(s['url'] == spec['url'] for s in progress['specs']):
            continue

        print(f"\nОбработка {spec['code']} {spec['name']} ({spec['level']})")
        vuz_urls = get_vuz_urls_for_spec(spec['url'], session, progress['errors'])
        spec['vuz_urls'] = vuz_urls
        progress['specs'].append(spec)
        print(f"  Найдено вузов: {len(vuz_urls)}")
        # Сохраняем прогресс после каждой специальности
        save_progress(progress)
        time.sleep(DELAY_SPEC)

    # Теперь у нас есть все специальности с их вузами. Собираем уникальные URL вузов
    all_university_urls = set()
    for spec in progress['specs']:
        all_university_urls.update(spec['vuz_urls'])

    # Определяем, какие вузы ещё не обработаны
    urls_to_process = [url for url in all_university_urls if url not in progress['universities']]
    print(f"\nВсего уникальных URL вузов: {len(all_university_urls)}. Не обработано: {len(urls_to_process)}")

    # Сбор названий вузов
    print("\nСбор названий вузов...")
    for idx, url in enumerate(urls_to_process, 1):
        print(f"  [{idx}/{len(urls_to_process)}] {url}")
        name = get_full_university_name(url, session, progress['errors'])
        if name:
            progress['universities'][url] = name
        else:
            # Если не удалось получить имя, сохраняем URL как заглушку
            progress['universities'][url] = url
        # Сохраняем прогресс после каждого вуза
        save_progress(progress)
        time.sleep(DELAY_VUZ)

    # Сохраняем финальные данные
    save_final_data(progress)

    # Выводим отчёт
    print("\n" + "="*60)
    print("ИТОГОВЫЙ ОТЧЁТ")
    print(f"Успешно обработано специальностей: {len(progress['specs'])}")
    print(f"Успешно обработано вузов: {len(progress['universities'])}")
    print(f"Всего ошибок: {len(progress['errors'])}")
    if progress['errors']:
        print("\nСписок ошибок:")
        for i, err in enumerate(progress['errors'], 1):
            print(f"  {i}. {err['type']} - {err.get('url', '')} : {err.get('error', '')}")
    print(f"\n✅ Данные сохранены в {SAVE_FILE}")
    print(f"✅ Прогресс сохранён в {PROGRESS_FILE}")

if __name__ == '__main__':
    main()