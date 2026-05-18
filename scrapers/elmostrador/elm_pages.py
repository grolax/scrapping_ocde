import requests
from bs4 import BeautifulSoup
import re
import json
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def extract_news_data():
    input_file = BASE_DIR / "urls_ocde.txt"
    output_file = BASE_DIR / "news_ocde_data.json"

    if not os.path.exists(input_file):
        print(f"Error: No se encuentra el archivo {input_file}")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    }

    results = []
    total = len(urls)

    print(f"--- Iniciando extracción de {total} noticias ---")

    try:
        for i, url in enumerate(urls, 1):
            try:
                # Mostrar progreso
                print(f"[{i}/{total}] Procesando: {url[:60]}...", end="\r")

                # 1. Extraer fecha de la URL
                date_match = re.search(r"/(\d{4}/\d{2}/\d{2})/", url)
                date = date_match.group(1) if date_match else "N/A"

                response = requests.get(url, headers=headers, timeout=15)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")

                # 2. Título (h1)
                title_tag = soup.find("h1")
                title = title_tag.get_text(strip=True) if title_tag else "Sin título"

                # 3. Autor (slug desde el href)
                author_tag = soup.find("a", class_="the-single-author__media")
                author_slug = "anónimo"
                if author_tag and author_tag.get("href"):
                    author_match = re.search(r"/autor/([^/]+)/", author_tag["href"])
                    if author_match:
                        author_slug = author_match.group(1)

                # 4. Metadata relevante (Corregido el error de 'name')
                meta_desc = soup.find("meta", property="og:description")
                description = meta_desc["content"] if meta_desc else ""

                # Forma correcta de buscar por atributo 'name'
                meta_keywords = soup.find("meta", attrs={"name": "keywords"})
                keywords = meta_keywords["content"] if meta_keywords else ""

                # 5. Cuerpo de la noticia
                content_div = soup.find("div", class_="d-the-single-wrapper__text")
                body_text = ""
                if content_div:
                    paragraphs = [
                        p.get_text(strip=True) for p in content_div.find_all("p")
                    ]
                    body_text = "\n".join(paragraphs)

                # 6. Filtrado y validación de OCDE
                search_text = f"{title} {description} {body_text}".lower()

                if "ocde" in search_text:
                    news_item = {
                        "url": url,
                        "date": date,
                        "title": title,
                        "author": author_slug,
                        "description": description,
                        "keywords": keywords,
                        "body": body_text,
                        "mentions_ocde": True,
                    }
                    results.append(news_item)

            except Exception as e:
                print(f"\nError procesando {url}: {e}")
                continue

    except KeyboardInterrupt:
        print(
            "\n\nProceso interrumpido por el usuario. Guardando lo obtenido hasta ahora..."
        )

    # Guardar resultados
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=4)

    print("\n--- Proceso completado ---")
    print(f"Noticias analizadas: {i}")
    print(f"Noticias que mencionan OCDE (en cuerpo o metadata): {len(results)}")
    print(f"Datos guardados en {output_file}")


if __name__ == "__main__":
    extract_news_data()
