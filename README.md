# Meu GraviTrax

App Django feito a partir da GraviSheet 12.03 (Masked Marble): conteúdo dos sets, sets que você tem e tracks para montar.

## Rodar no computador

```sh
./start.sh
```

O script usa a `.venv` desta pasta se ela já existir (e cria uma se não existir), instala o que faltar, prepara o banco e liga o app. Não precisa ativar a `.venv` antes. Para parar, use Ctrl+C. Rode de novo depois de cada atualização do código.

Abra http://localhost:8000 e crie sua conta. Para copiar os sets já marcados na planilha para ela, use em outro terminal:

```sh
.venv/bin/python manage.py load_catalog --owner seu@email.com
```

Neste modo os e-mails (como o de recuperar senha) aparecem no terminal.

### Abrir no celular pela mesma rede

Coloque o IP do computador no `.env`, por exemplo `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.0.10`. Rode `./start.sh 0.0.0.0:8000` e abra `http://192.168.0.10:8000` no celular. Use só em rede de confiança, porque aqui não há https.

### Entrar no admin

```sh
.venv/bin/python manage.py createsuperuser
```

Depois abra http://localhost:8000/admin/ e entre com o e-mail ou o nome de usuário.

## Atualizar os dados

Baixe a planilha como .xlsx e rode:

```sh
.venv/bin/python manage.py import_gravisheet "caminho/da/planilha.xlsx"
```

As quantidades de cada conta são mantidas. Se a planilha vier sem os nomes e códigos das tracks, o comando mantém as tracks atuais e avisa. Isso acontece quando o Google Sheets não tem permissão para trazer os dados da planilha de origem: abra a aba "Tracks to Build", clique em "Permitir acesso" na célula com `#REF!` e baixe de novo.

## Idiomas

O app está em português, inglês, holandês e francês. Os textos são escritos em português no código e traduzidos em `locale/`. Depois de mudar um texto, atualize as traduções (precisa do `gettext`, no Mac `brew install gettext`):

```sh
.venv/bin/python manage.py makemessages -l en -l nl -l fr --no-location --ignore=.venv
# edite locale/*/LC_MESSAGES/django.po
.venv/bin/python manage.py compilemessages --ignore=.venv
```

Nomes de sets, peças e tracks e as notas ficam como na planilha.

## Regra do filtro

Uma track dá para montar quando, para cada peça, a quantidade pedida é menor ou igual à soma dos sets da conta. Bolinhas contam juntas, de qualquer cor. É a mesma fórmula da planilha.

## Publicar

1. Copie `.env.example` para `.env` e preencha. `SECRET_KEY` é obrigatória, e o e-mail precisa funcionar para confirmar contas.
2. `pip install -r requirements-prod.txt`
3. `python manage.py migrate && python manage.py createcachetable && python manage.py load_catalog && python manage.py collectstatic --noinput`
4. `gunicorn config.wsgi`

Com `DEBUG=False` o app exige https, cookies seguros e e-mail confirmado. Atrás de um proxy, ajuste `BEHIND_HTTPS_PROXY` e `TRUSTED_PROXY_COUNT`.

## Testes

```sh
.venv/bin/python manage.py test
```
