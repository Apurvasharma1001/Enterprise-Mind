const API_URL = process.env.API_URL ?? "http://localhost:8000";

/** The API has refused a request. The message is the reason that it gave. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Nothing answers at the API's address. */
export class ApiUnreachable extends Error {}

export async function getFromApi<Reply>(path: string, accessToken: string): Promise<Reply> {
  const response = await send(path, { headers: { authorization: `Bearer ${accessToken}` } });
  return response.json();
}

export function postToApi(path: string, body: object): Promise<Response> {
  return send(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function send(path: string, request: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, request);
  } catch (error) {
    throw new ApiUnreachable(`Nothing answers at ${API_URL}`, { cause: error });
  }
  if (!response.ok) {
    throw new ApiError(response.status, await readReason(response));
  }
  return response;
}

async function readReason(response: Response): Promise<string> {
  const isJson = response.headers.get("content-type") === "application/json";
  const detail = isJson ? (await response.json()).detail : null;
  return typeof detail === "string" ? detail : `The API answered with status ${response.status}`;
}
