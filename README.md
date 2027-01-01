# Abyssal Covenant — Wiki

Wiki estática gerada dos dados do jogo (cartas, heróis, inimigos, relíquias, poções, eventos, status).

    pip install pyyaml pillow numpy
    python build_wiki.py "C:\caminho\abyssal-covenant"

Sem argumento, usa `../abyssal-covenant`. O site é gerado e publicado automaticamente (GitHub Actions, a cada 6 h e sob demanda). Para ver local: `python build_wiki.py` e abra `site/index.html`.
