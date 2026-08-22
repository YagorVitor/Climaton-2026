import { describe, expect, it } from 'vitest'
import { isSecureBrowserContext } from './security'

describe('isSecureBrowserContext', () => {
  it('only accepts a secure browser context for credentials and geolocation', () => {
    expect(isSecureBrowserContext(true)).toBe(true)
    expect(isSecureBrowserContext(false)).toBe(false)
    expect(isSecureBrowserContext(undefined)).toBe(false)
  })
})
