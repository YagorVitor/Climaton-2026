export function isDemoBenchmark(item) {
  return /^DEMONSTRAÇÃO\b/iu.test(item?.public_summary || '')
}

export function benchmarkIntroduction(item) {
  return item.case_summary || item.similarity_explanation || item.public_summary
}

export function benchmarkEmailLinks(item) {
  const title = item.case_title || item.public_summary
  const subject = `Écodados: ${title}`
  const body = `Olá! Consultei no Écodados o caso "${title}", de ${item.jurisdiction_city}/${item.jurisdiction_state}.\n\n${item.similarity_explanation || ''}\n\nGostaria de saber como vocês organizaram essa ação e quais dificuldades encontraram. Podemos conversar?`
  const query = new URLSearchParams({ subject, body })
  const gmail = new URLSearchParams({ view: 'cm', fs: '1', to: item.institutional_contact_email, su: subject, body })
  return {
    email: `mailto:${encodeURIComponent(item.institutional_contact_email)}?${query}`,
    gmail: `https://mail.google.com/mail/?${gmail}`,
  }
}
