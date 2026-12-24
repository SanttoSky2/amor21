# Amor 21 na web ❤️21 — publicar grátis (HTTPS)

**Alteração feita:** o APK 3.0-web já nasce apontando para **https://amor21.onrender.com**
(sem IP local, sem mesmo Wi-Fi, tráfego sem criptografia desligado no Android).
O site/app usa a própria origem quando aberto no navegador.

## O que falta para ficar online de verdade (1 conta gratuita)
Nenhuma hospedagem está conectada ainda. O caminho gratuito escolhido é o **Render (plano free)**,
que dá HTTPS automático no endereço `amor21.onrender.com` se o nome estiver livre.

1. Criar conta grátis no Render com o GitHub do Santto (sem cartão no plano free).
2. Subir esta pasta `web/` para um repositório GitHub novo, ex.: `SanttoSky2/amor21`
   (o `render.yaml` na raiz já configura tudo: serviço `amor21`, plano free,
   `AMOR21_SEED_DEMO=1` e senha de moderação gerada pelo Render).
3. No Render: **New → Blueprint** → escolher o repositório → **Apply**.
4. Esperar o deploy e conferir `https://amor21.onrender.com/api/health`
   (tem que responder `"version":"web-3.0"`), o site em `/`, app em `/app`, moderação em `/admin`.
5. Se o nome `amor21` estiver ocupado, o Render dá outro endereço: trocar a URL
   no campo **Servidor do Amor 21 (web)** dentro do app (fica salva) e recompilar o APK com a URL final.

## Verdades do plano free
- Zero gasto, HTTPS incluso, cadastro continua **fechado por convite** + 18+ +
  autorização do responsável + aprovação da moderação. Nada de cadastro público.
- O serviço free "dorme" sem uso: a primeira abertura pode demorar ~1 minuto.
- O disco free é temporário: o SQLite pode resetar em novo deploy/reinício
  (as contas demo voltam sozinhas pelo `AMOR21_SEED_DEMO=1`).
  Antes de cadastro real valendo, migrar para banco persistente gratuito (ex.: Postgres free)
  + moderação diária + revisão jurídica/LGPD.
- Senha de moderação: fica nas variáveis de ambiente do Render (`AMOR21_ADMIN_TOKEN`), nunca no código.

## Testado aqui
- `plataforma/tests/test_api.py`: **21/21 verificações** (idade, convite, responsável,
  moderação, match real, conversa, Pix segurado, denúncia, bloqueio).
- APK `amor-21-web.apk` v3.0-web compilado e assinado (chave de teste), instala por cima do beta.
