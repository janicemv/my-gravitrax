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

## Publicar no Railway

O `Dockerfile` cuida de tudo: instala, prepara os arquivos estáticos, cria as tabelas, carrega o catálogo e liga o app. Não use `railway.json`, que o Railway deixa de ler em 1/1/2027.

No serviço do app, em **Variables**:

| Variável | Valor |
| --- | --- |
| `SECRET_KEY` | gere com `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (use o nome do seu serviço de banco) |
| `RESEND_API_KEY` | chave criada em resend.com |
| `DEFAULT_FROM_EMAIL` | um endereço do domínio verificado no Resend |
| `ALLOW_SIGNUP` | `False` depois de criar sua conta, se só você for usar |

O domínio do Railway, o https e o IP dos visitantes são configurados sozinhos. Para um domínio próprio adicional, use `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`.

Em **Settings**: gere o domínio em Networking e use `/health/` como Healthcheck Path.

Sem `RESEND_API_KEY` (ou `EMAIL_URL`), o cadastro não pede confirmação de e-mail e a pessoa entra direto. Os links de recuperar senha só aparecem nos logs do serviço. Eles dão acesso à conta, então não os compartilhe.

Quando você configurar o e-mail, a confirmação volta sozinha. Quem se cadastrou antes precisa confirmar o endereço no próximo login.

Cada deploy recarrega sets, peças e tracks do `catalog.json`. As contas e quantidades são mantidas, mas mudanças feitas no catálogo pelo admin são desfeitas.

Em outro servidor, o mesmo `Dockerfile` funciona. Veja as variáveis em `.env.example`.

## Testes

```sh
.venv/bin/python manage.py test
```
