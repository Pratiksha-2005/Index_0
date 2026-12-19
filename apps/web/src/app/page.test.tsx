import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomePage from "@/app/page";

describe("HomePage", () => {
  it("renders the INDEX_0 branded starter heading", () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", { level: 1, name: "INDEX_0" }),
    ).toBeInTheDocument();
    expect(screen.getByText("INDEX_0 Control Plane")).toBeInTheDocument();
  });
});
