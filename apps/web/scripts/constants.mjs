export const ERROR_EVENT = "error";
export const LOOPBACK_HOST = "127.0.0.1";
export const SERVER_COMMAND = "start";
export const PIPE_STDIO = "pipe";
export const DATA_EVENT = "data";
export const CLOSE_EVENT = "close";
export const CONFIG_API_PATH = "/api/config";
export const SESSION_API_PATH = "/api/session";
export const DESK_NONCE_HEADER = "x-acp-desk-nonce";
export const CHAT_API_PATH = "/api/chat";
export const POST_METHOD = "POST";
export const JSON_CONTENT_TYPE = "application/json";
export const USER_ROLE = "user";
export const TEXT_KIND = "text";

export function isString(value) {
  return typeof value === "string";
}
