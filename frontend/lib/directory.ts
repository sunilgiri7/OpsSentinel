import createClient from "openapi-fetch";
import type {paths, components} from "./schema";

export type DirectoryPermissions = components["schemas"]["DirectoryPermissions"];
const client = createClient<paths>({baseUrl: "/api/v1", cache: "no-store"});

export async function directoryPermissions(workspace: string): Promise<DirectoryPermissions> {
  const {data, response} = await client.GET("/workspaces/{workspace_id}/permissions", {
    params: {path: {workspace_id: workspace}},
  });
  if (!data) throw Error(response.status === 403 ? "Workspace access denied." : "Unable to load workspace access.");
  return data;
}
