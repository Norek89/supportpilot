import { redirect } from "@/i18n/navigation";
import { initPageLocale } from "@/i18n/page-locale";

export default async function Home({ params }: PageProps<"/[locale]">) {
  const locale = await initPageLocale(params);
  // The app shell decides whether the user is signed in and redirects to /login if not.
  redirect({ href: "/dashboard", locale });
}
