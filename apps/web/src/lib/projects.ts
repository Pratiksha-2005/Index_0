import { apiClient } from "@/lib/api";

export const MIN_PROJECT_NAME_LENGTH = 1;
export const MAX_PROJECT_NAME_LENGTH = 255;

export interface Project {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  created_at: string;
}

export interface ProjectCreateRequest {
  name: string;
  description?: string | null;
}

export interface ProjectCreateFieldErrors {
  name?: string;
  description?: string;
}

export function validateProjectCreateInput(
  input: ProjectCreateRequest,
): ProjectCreateFieldErrors {
  const errors: ProjectCreateFieldErrors = {};

  const trimmedName = input.name.trim();
  if (trimmedName.length < MIN_PROJECT_NAME_LENGTH) {
    errors.name = "Project name is required.";
  } else if (trimmedName.length > MAX_PROJECT_NAME_LENGTH) {
    errors.name = `Project name must not exceed ${MAX_PROJECT_NAME_LENGTH} characters.`;
  }

  return errors;
}

export function buildProjectCreatePayload(
  input: ProjectCreateRequest,
): ProjectCreateRequest {
  const trimmedName = input.name.trim();
  const trimmedDescription = input.description?.trim() ?? "";
  if (!trimmedDescription) {
    return { name: trimmedName };
  }
  return {
    name: trimmedName,
    description: trimmedDescription,
  };
}

export async function fetchOrganizationProjects(
  organizationId: string,
  signal?: AbortSignal,
): Promise<Project[]> {
  const response = await apiClient.get<Project[]>(
    `/organizations/${encodeURIComponent(organizationId)}/projects`,
    { signal },
  );
  return response.data;
}

export async function createOrganizationProject(
  organizationId: string,
  payload: ProjectCreateRequest,
): Promise<Project> {
  const body = buildProjectCreatePayload(payload);
  const response = await apiClient.post<Project>(
    `/organizations/${encodeURIComponent(organizationId)}/projects`,
    body,
  );
  return response.data;
}
