export const INSECURE_CONTEXT_MESSAGE = 'Esta conexão não é segura. Para proteger credenciais e permitir localização, acesse por HTTPS ou use http://localhost neste computador.'

export function isSecureBrowserContext(value = globalThis.isSecureContext) {
  return value === true
}
