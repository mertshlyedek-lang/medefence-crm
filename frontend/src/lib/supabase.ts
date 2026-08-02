import { createClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

if (!supabaseUrl || !supabaseAnonKey) {
  throw new Error(
    "Supabase yapılandırması bulunamadı. `.env.local` dosyasına " +
      "NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_ANON_KEY " +
      "değerlerini ekleyin (bkz. .env.example)."
  );
}

export const supabase = createClient(supabaseUrl, supabaseAnonKey);
