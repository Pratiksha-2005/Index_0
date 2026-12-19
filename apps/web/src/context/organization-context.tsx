"use client";

import axios from "axios";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "@/context/auth-context";
import { normalizeApiError, type NormalizedApiError } from "@/lib/api";
import {
  fetchUserOrganizations,
  type Organization,
} from "@/lib/organizations";

export interface OrganizationContextValue {
  organizations: Organization[];
  isLoading: boolean;
  error: NormalizedApiError | null;
  selectedOrganizationId: string | null;
  selectedOrganization: Organization | null;
  selectOrganization: (organizationId: string) => boolean;
  clearSelection: () => void;
  refreshOrganizations: () => Promise<void>;
}

const OrganizationContext = createContext<OrganizationContextValue | null>(
  null,
);

export function OrganizationProvider({ children }: { children: ReactNode }) {
  const { status } = useAuth();

  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [hasFetched, setHasFetched] = useState<boolean>(false);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<
    string | null
  >(null);

  const inFlightRef = useRef<boolean>(false);
  const requestIdRef = useRef<number>(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const mountedRef = useRef<boolean>(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortControllerRef.current?.abort();
    };
  }, []);

  const loadOrganizations = useCallback(async () => {
    if (status !== "authenticated" || inFlightRef.current) {
      return;
    }

    inFlightRef.current = true;
    const currentRequestId = ++requestIdRef.current;

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    setIsLoading(true);
    setError(null);

    try {
      const items = await fetchUserOrganizations(controller.signal);

      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }

      setOrganizations(items);
      setSelectedOrganizationId((prevSelectedId) => {
        if (!prevSelectedId) {
          return null;
        }
        return items.some((org) => org.id === prevSelectedId)
          ? prevSelectedId
          : null;
      });
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        axios.isCancel(err) ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }

      setOrganizations([]);
      setSelectedOrganizationId(null);
      setError(normalizeApiError(err));
    } finally {
      if (currentRequestId === requestIdRef.current) {
        inFlightRef.current = false;
        if (mountedRef.current && !controller.signal.aborted) {
          setHasFetched(true);
          setIsLoading(false);
        }
      }
    }
  }, [status]);

  useEffect(() => {
    if (status === "authenticated") {
      void loadOrganizations();
      return () => {
        abortControllerRef.current?.abort();
        inFlightRef.current = false;
        requestIdRef.current += 1;
      };
    }

    abortControllerRef.current?.abort();
    inFlightRef.current = false;
    requestIdRef.current += 1;
    setOrganizations([]);
    setSelectedOrganizationId(null);
    setError(null);
    setHasFetched(false);
    setIsLoading(false);
  }, [loadOrganizations, status]);

  const selectOrganization = useCallback(
    (organizationId: string): boolean => {
      const exists = organizations.some((org) => org.id === organizationId);
      if (!exists) {
        return false;
      }
      setSelectedOrganizationId(organizationId);
      return true;
    },
    [organizations],
  );

  const clearSelection = useCallback(() => {
    setSelectedOrganizationId(null);
  }, []);

  const selectedOrganization = useMemo(() => {
    if (!selectedOrganizationId) {
      return null;
    }
    return (
      organizations.find((org) => org.id === selectedOrganizationId) ?? null
    );
  }, [organizations, selectedOrganizationId]);

  const effectiveIsLoading =
    isLoading || (status === "authenticated" && !hasFetched && error === null);

  const value = useMemo<OrganizationContextValue>(
    () => ({
      organizations,
      isLoading: effectiveIsLoading,
      error,
      selectedOrganizationId,
      selectedOrganization,
      selectOrganization,
      clearSelection,
      refreshOrganizations: loadOrganizations,
    }),
    [
      clearSelection,
      effectiveIsLoading,
      error,
      loadOrganizations,
      organizations,
      selectOrganization,
      selectedOrganization,
      selectedOrganizationId,
    ],
  );

  return (
    <OrganizationContext.Provider value={value}>
      {children}
    </OrganizationContext.Provider>
  );
}

export function useOrganization(): OrganizationContextValue {
  const context = useContext(OrganizationContext);
  if (!context) {
    throw new Error(
      "useOrganization must be used within an OrganizationProvider.",
    );
  }
  return context;
}
