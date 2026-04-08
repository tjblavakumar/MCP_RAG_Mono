from mcp_server.services.link_extractor import extract_pdf_csv_links


def url_extract_links(url: str) -> dict:
    links = extract_pdf_csv_links(url)
    return {"links": links}
