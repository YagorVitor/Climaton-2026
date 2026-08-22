# ADR 0001 — identidade provisória e retenção mínima de PII

- Status: aceito provisoriamente
- Data: 2026-08-22

## Contexto

O cadastro próprio exige CPF, telefone, e-mail, CEP institucional e setor, mas ainda não estão
aprovados o provedor externo de CPF, a verificação do vínculo com a gestão pública, o serviço de
e-mail, a base legal e os prazos de retenção desses dados.

## Decisão

- Validar os dígitos do CPF localmente e persistir somente HMAC para unicidade. Não persistir o
  CPF reversível nem enviá-lo a terceiros.
- Persistir telefone e e-mail somente no registro privado do gestor, pois continuam sendo campos
  vinculantes do cadastro. Não incluí-los em tokens, logs ou auditoria.
- Registrar `cpf_verification_status=LOCAL_ONLY`, `public_service_link_status=PENDING` e
  `email_verified=false` até existirem processos aprovados.
- Permitir login do cadastro pendente no MVP para manter a fatia testável. Nenhum status pendente
  equivale a comprovação de identidade ou vínculo público.
- Criar somente gestores em cadastro público. O provisionamento de administradores permanece fora
  de endpoints públicos.

## Consequências

A plataforma ainda não comprova a identidade civil, a titularidade do e-mail nem o vínculo do
gestor. Antes de produção, produto, segurança e jurídico devem aprovar provedores, finalidade,
base legal, retenção, recuperação de conta e provisionamento administrativo; então esta decisão
deve ser substituída por uma ADR definitiva.
