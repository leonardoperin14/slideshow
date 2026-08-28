# Segurança

Este repositório público contém apenas código, configurações de exemplo e
conteúdo demonstrativo.

Não versionar:

- `.env` ou qualquer arquivo com chaves, tokens, cookies ou senhas;
- arquivos dentro de `banco de imagems/` e `styles/`;
- referências baixadas, imagens pessoais e arquivos gerados em `output/`.

Use `.env.example` como modelo e preencha as credenciais somente no ambiente
local. Antes de qualquer push, confira:

```bash
git status --short --ignored
git ls-files | findstr /i ".env banco de imagems styles references output"
```

Se uma credencial for exposta, revogue-a imediatamente no respectivo provedor,
gere outra e só depois atualize o `.env` local.
