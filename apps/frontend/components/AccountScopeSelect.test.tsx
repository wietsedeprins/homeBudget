import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { accountsInScope, scopeParams } from "@/lib/api";
import { account, savingsAccount } from "@/tests/fixtures";

import { AccountScopeSelect } from "./AccountScopeSelect";

const hidden = account({ id: 3, name: null, iban_masked: "BE** **** **** 0001", is_hidden: true });

describe("AccountScopeSelect", () => {
  it("biedt alle rekeningen, soorten en losse rekeningen aan", () => {
    const onChange = vi.fn();
    render(<AccountScopeSelect accounts={[account(), savingsAccount, hidden]} value="" onChange={onChange} />);
    expect(screen.getByRole("option", { name: "Alle rekeningen" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Zichtrekeningen" })).toHaveValue("kind:checking");
    expect(screen.getByRole("option", { name: "BE** **** **** 0001 (verborgen)" })).toHaveValue("account:3");
    expect(screen.getByText("1 verborgen rekening(en) tellen niet mee.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Rekeningen"), { target: { value: "kind:savings" } });
    expect(onChange).toHaveBeenCalledWith("kind:savings");
  });

  it("verschijnt niet bij één rekening", () => {
    const { container } = render(<AccountScopeSelect accounts={[account()]} value="" onChange={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("scope helpers", () => {
  it("zet de keuze om naar queryparameters en rekeningen", () => {
    expect(scopeParams("")).toEqual({});
    expect(scopeParams("account:7")).toEqual({ account_id: 7 });
    expect(scopeParams("kind:joint")).toEqual({ account_kind: "joint" });
    const all = [account(), savingsAccount, hidden];
    expect(accountsInScope(all).map((a) => a.id)).toEqual([1, 2]);
    expect(accountsInScope(all, "kind:savings").map((a) => a.id)).toEqual([2]);
    expect(accountsInScope(all, "account:3").map((a) => a.id)).toEqual([3]);
  });
});
