import { expect, type APIRequestContext } from "@playwright/test";

const MAILPIT_URL = process.env.MAILPIT_URL ?? "http://localhost:8025";

/** Waits for the newest e-mail to `to` and returns the path+query of the first link in it. */
export async function linkFromLatestMail(
  request: APIRequestContext,
  to: string,
  subjectContains: string,
): Promise<string> {
  let link: string | undefined;
  await expect
    .poll(
      async () => {
        const search = await request.get(`${MAILPIT_URL}/api/v1/search`, {
          params: { query: `to:"${to}" subject:"${subjectContains}"` },
        });
        const { messages } = (await search.json()) as { messages: Array<{ ID: string }> };
        if (!messages?.length) return false;
        const message = await request.get(`${MAILPIT_URL}/api/v1/message/${messages[0].ID}`);
        const { Text } = (await message.json()) as { Text: string };
        const match = Text.match(/https?:\/\/\S+/);
        link = match?.[0];
        return Boolean(link);
      },
      { timeout: 20_000, message: `e-mail "${subjectContains}" to ${to}` },
    )
    .toBe(true);
  const url = new URL(link!);
  return `${url.pathname}${url.search}`;
}
