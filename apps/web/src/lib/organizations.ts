import { apiClient } from "@/lib/api";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export async function fetchUserOrganizations(
  signal?: AbortSignal,
): Promise<Organization[]> {
  const response = await apiClient.get<Organization[]>("/organizations", {
    signal,
  });
  return response.data;
}
