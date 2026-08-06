import { createClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey);

if (!isSupabaseConfigured) {
  // Sayfaların (özellikle build/preview aşamasında `.env.local` henüz
  // eklenmemişken) tamamen çökmesini önlemek için burada `throw` etmiyoruz.
  // Geçerli olmayan bir client, ilk gerçek Supabase isteğinde (insert/select/
  // realtime) hata fırlatır ve bu, çağıran taraflardaki mevcut try/catch +
  // hata bildirimleriyle zaten kullanıcıya nazikçe gösterilir.
  console.warn(
    "[supabase] Yapılandırma bulunamadı. `.env.local` dosyasına " +
      "NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_ANON_KEY " +
      "değerlerini ekleyin (bkz. .env.example). Şimdilik geçici bir " +
      "placeholder ile devam ediliyor; Supabase'e yapılan istekler " +
      "başarısız olacaktır."
  );
}

export const supabase = createClient(
  supabaseUrl || "https://placeholder.supabase.co",
  supabaseAnonKey || "placeholder-anon-key"
);
