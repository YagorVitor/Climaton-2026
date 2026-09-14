import { useCallback, useEffect, useRef, useState } from 'react'
import { INSECURE_CONTEXT_MESSAGE, isSecureBrowserContext } from '../utils/security'
import { isWorldCoordinate } from '../utils/coordinates'

const unsupported = 'Seu navegador não oferece geolocalização.'

export function useGeolocation({ auto = true } = {}) {
  const mounted = useRef(true)
  const requestInFlight = useRef(false)
  const requestGeneration = useRef(0)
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
        coords: null,
        loading: false,
        error: `${INSECURE_CONTEXT_MESSAGE} O mapa continuará usando a região disponível.`,
      }))
      return
    }
    if (!navigator.geolocation) {
      setState((current) => ({ ...current, coords: null, loading: false, error: unsupported }))
      return
    }
    if (requestInFlight.current) return
    requestInFlight.current = true
    const generation = ++requestGeneration.current
    setState((current) => ({ ...current, loading: true, error: '' }))
    const onError = (error) => {
      if (!mounted.current || generation !== requestGeneration.current) return
      requestInFlight.current = false
      const messages = {
        1: 'Localização não autorizada. Usando os dados regionais disponíveis.',
        2: 'Localização indisponível. Usando os dados regionais disponíveis.',
        3: 'A localização demorou demais. Usando os dados regionais disponíveis.',
      }
      setState((current) => ({
        ...current, coords: null, loading: false,
        error: messages[error?.code] || 'Não foi possível obter sua localização.',
      }))
    }
    try {
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          if (!mounted.current || generation !== requestGeneration.current) return
          if (!isWorldCoordinate([coords?.longitude, coords?.latitude])) {
            onError({ code: 2 })
            return
          }
          requestInFlight.current = false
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
        onError,
        { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 },
      )
    } catch (error) {
      onError(error)
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    let active = true
    let permission
    let previousPermission = 'unknown'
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
        if (!active) return
        permissionChange = () => {
          if (!active) return
          const revoked = permission.state === 'denied'
            || (previousPermission === 'granted' && permission.state !== 'granted')
          previousPermission = permission.state
          if (revoked) {
            requestGeneration.current += 1
            requestInFlight.current = false
          }
          setState((current) => ({
            ...current,
            permissionState: permission.state,
            ...(revoked ? { coords: null, loading: false } : {}),
          }))
        }
        permissionChange()
        permission.addEventListener('change', permissionChange)
      } catch {
        // A Permissions API é opcional; a geolocalização continua disponível.
      }
      if (auto && active && !automaticRequestMade.current) {
        automaticRequestMade.current = true
        requestLocation()
      }
    }
    readPermission()
    return () => {
      mounted.current = false
      active = false
      requestGeneration.current += 1
      requestInFlight.current = false
      automaticRequestMade.current = false
      if (permission && permissionChange) {
        permission.removeEventListener('change', permissionChange)
      }
    }
  }, [auto, requestLocation])

  return { ...state, requestLocation }
}
