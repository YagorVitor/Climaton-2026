import { useCallback, useEffect, useRef, useState } from 'react'

const unsupported = 'Seu navegador não oferece geolocalização.'

export function useGeolocation({ auto = true } = {}) {
  const mounted = useRef(true)
  const [state, setState] = useState({
    loading: auto,
    error: '',
    coords: null,
    permissionState: 'unknown',
  })

  const requestLocation = useCallback(() => {
    if (!navigator.geolocation) {
      setState((current) => ({ ...current, loading: false, error: unsupported }))
      return
    }
    setState((current) => ({ ...current, loading: true, error: '' }))
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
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
        if (!mounted.current) return
        const messages = {
          1: 'Localização não autorizada. Usando o território do diagnóstico.',
          2: 'Localização indisponível. Usando o território do diagnóstico.',
          3: 'A localização demorou demais. Usando o território do diagnóstico.',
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
      if (!navigator.permissions?.query) {
        if (auto) requestLocation()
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
      if (auto && mounted.current) requestLocation()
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
