# Amor 21 beta 2.0 — plataforma (banco + site + app) ❤️21

Amizade e amor para **adultos com síndrome de Down**, acessível e seguro.
Funções equivalentes às de apps de conhecer pessoas, **sem copiar marca, código ou visual de ninguém**.

## O que já funciona de verdade
- **Banco de dados SQLite** (`amor21.db`): contas, convites, responsáveis, perfis/fotos, curtidas, matches, mensagens, bloqueios, denúncias, encontros, caixa de saída e auditoria.
- **Site** (`/`), **app** (`/app`), **moderação** (`/admin`), privacidade e regras em linguagem simples.
- **Cadastro fechado**: só com convite + 18+ + autorização de pai/mãe/responsável (código) + aprovação da moderação. Sem isso, o perfil não aparece e não vê ninguém.
- **Descobrir**: uma pessoa por vez, 💛 Quero conhecer / ⭐ Super / ✋ Agora não, ↩️ desfazer, gostos em comum, distância em km (nunca endereço), filtros de idade/distância/quem ver.
- **Match real**: conversa só abre com aceite mútuo. Frases rápidas, pictogramas que falam, voz que lê devagar, falar-e-escrever, encontro seguro (lugar público), bloquear/denunciar em um toque.
- **Segurança**: mensagem com Pix/senha/foto íntima/segredo é segurada para a moderação; responsável não lê conversas; apagar conta no app; senhas com PBKDF2, sessões com token guardado só como hash.
- **Acessibilidade**: 🔊 Ouvir em toda tela, 📣 falar tocando em desenhos, letras maiores, alto contraste, botões grandes, câmera com efeitos (coração 21, fita azul/amarela, brilho, colorido, P&B, óculos, chapéu).
- **Configurações**: perfil com até 6 fotos, mostrar/ocultar perfil, avisos, filtros, acessibilidade, sair e apagar conta.

## Rodar (custo zero, sem instalar nada — só Python 3)
```bash
cd plataforma
AMOR21_ADMIN_TOKEN=<sua-senha-da-moderacao> python3 server.py --seed-demo
# site: http://localhost:8787 · app: /app · moderação: /admin
```
Contas demo (fictícias, marcadas demo): `ana@demo.amor21`, `pedro@demo.amor21`, `lucia@demo.amor21` — senha `demo1234`.
Convites de teste local: `AMOR21-DEMO01`, `AMOR21-DEMO02` (não usar em produção).

No Windows (Victus): `set AMOR21_ADMIN_TOKEN=<sua-senha-da-moderacao> e `py server.py --seed-demo`.

## Fluxo real de entrada (beta fechado)
1. Moderação gera convite em `/admin` e entrega à pessoa/associação.
2. Pessoa cadastra; o código do responsável cai na **caixa de saída** do `/admin`.
3. Equipe envia o código ao responsável por WhatsApp/e-mail (manual, custo zero) e marca enviado.
4. Responsável passa o código; a pessoa confirma no app.
5. Moderação confere perfil/fotos e aprova em `/admin`. Só então aparece para os outros.

## Testes
```bash
python3 tests/test_api.py   # 21 verificações: idade, convite, responsável, moderação, match, risco, bloqueio
```

## Publicar sem gastar (quando aprovar)
- **Agora**: rodar no Victus e testar com a família/associação na rede local.
- **Internet grátis**: hospedagem com plano gratuito que rode Python (ex.: PythonAnywhere/Render free) — atenção: disco gratuito pode apagar o SQLite; para valer, migrar o banco para Postgres gratuito e ligar HTTPS. Não abrir cadastro público antes de moderação diária, revisão jurídica/LGPD e verificação de idade confiável.
- APK beta 2.0 já aponta para este servidor: no app, campo Servidor = http://IP-do-computador:8787 (mesmo Wi-Fi). Guia completo em ../COMO-TESTAR-BETA.md

## Verdades e limites
- Pessoas demo são fictícias. Nenhum cadastro real foi aberto e nada foi publicado.
- Verificação de idade hoje é data de nascimento + responsável + moderação; lançamento público exige verificação mais forte (ECA Digital).
- Antes de divulgar: busca de marca Amor 21 no INPI (classes 9/42/45), ouvir adultos com SD e associação em João Pessoa.
