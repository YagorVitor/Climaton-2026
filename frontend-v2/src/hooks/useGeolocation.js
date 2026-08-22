import { useCallback, useEffect, useRef, useState } from 'react'
import { INSECURE_CONTEXT_MESSAGE, isSecureBrowserContext } from '../utils/security'

const unsupported = 'Seu navegador não oferece geolocalização.'

export function useGeolocation({ auto = true } = {}) {
  const mounted = useRef(true)
  const requestInFlight = useRef(false)
  const automaticRequestMade = useRef(false)
  const [state, setState] = useState({
    loading: auto,
    error: '',
    coords: null,
    permissionState: 'unknown',
  })

  const requestLocation = useCallback(() => {
    if (!isSecureBrowserContext()) {
      setState((current) => ({
        ...current,
        loading: false,
        error: `${INSECURE_CONTEXT_MESSAGE} O mapa continuará usando a região disponível.`,
      }))
      return
    }
    if (!navigator.geolocation) {
      setState((current) => ({ ...current, loading: false, error: unsupported }))
      return
    }
    if (requestInFlight.current) return
    requestInFlight.current = true
    setState((current) => ({ ...current, loading: true, error: '' }))
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        requestInFlight.current = false
        if (!mounted.current) return
        setState((current) => ({
          ...current,
          loading: false,
          error: '',
          coords: {
            latitude: coords.latitude,
            longitude: coords.longitude,
            accuracy: coords.accuracy,
          },
        }))
      },
      (error) => {
        requestInFlight.current = false
        if (!mounted.current) return
        const messages = {
          1: 'Localização não autorizada. Usando os dados regionais disponíveis.',
          2: 'Localização indisponível. Usando os dados regionais disponíveis.',
          3: 'A localização demorou demais. Usando os dados regionais disponíveis.',
        }
        setState((current) => ({
          ...current,
          loading: false,
          error: messages[error.code] || 'Não foi possível obter sua localização.',
        }))
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 },
    )
  }, [])

  useEffect(() => {
    mounted.current = true
    let permission
    let permissionChange
    const readPermission = async () => {
      if (!isSecureBrowserContext()) {
        setState((current) => ({
          ...current,
          loading: false,
          error: auto ? `${INSECURE_CONTEXT_MESSAGE} O mapa continuará usando a região disponível.` : '',
        }))
        return
      }
      if (!navigator.permissions?.query) {
        if (auto && !automaticRequestMade.current) {
          automaticRequestMade.current = true
          requestLocation()
        }
        return
      }
      try {
        permission = await navigator.permissions.query({ name: 'geolocation' })
        if (!mounted.current) return
        permissionChange = () => setState((current) => ({
          ...current,
          permissionState: permission.state,
        }))
        permissionChange()
        permission.addEventListener('change', permissionChange)
      } catch {
        // A Permissions API é opcional; a geolocalização continua disponível.
      }
      if (auto && mounted.current && !automaticRequestMade.current) {
        automaticRequestMade.current = true
        requestLocation()
      }
    }
    readPermission()
    return () => {
      mounted.current = false
      if (permission && permissionChange) {
        permission.removeEventListener('change', permissionChange)
      }
    }
  }, [auto, requestLocation])

  return { ...state, requestLocation }
}
