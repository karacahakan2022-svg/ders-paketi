import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined

export const configured = Boolean(url && key && import.meta.env.VITE_API_URL)

// Davet ya da parola sıfırlama bağlantısıyla gelindiyse, Supabase adres satırını
// temizlemeden önce bunu not ediyoruz; giriş sonrası parola belirleme ekranı açılır.
const hash = typeof window !== 'undefined' ? window.location.hash : ''
export const arrivedToSetPassword = /type=(invite|recovery)/.test(hash)

export const supabase = createClient(url ?? 'http://localhost', key ?? 'yok', {
  auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
})
