import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { UploadDropzone } from "../src/components/UploadDropzone";

function drop(files: File[]) {
  const zone = screen.getByRole("button", { name: /add files/i });
  fireEvent.drop(zone, { dataTransfer: { files, types: ["Files"] } });
}

const file = (name: string, size = 10) => new File([new Uint8Array(size)], name);

describe("UploadDropzone", () => {
  it("rejects unsupported extension", () => {
    const onFiles = vi.fn();
    render(<UploadDropzone onFiles={onFiles} />);
    drop([file("a.exe")]);
    expect(screen.getByRole("alert")).toHaveTextContent("a.exe");
    expect(onFiles).not.toHaveBeenCalled();
  });

  it("accepts multiple valid files", () => {
    const onFiles = vi.fn();
    render(<UploadDropzone onFiles={onFiles} />);
    drop([file("scan.PDF"), file("ledger.xlsx"), file("photo.jpeg"), file("register.csv")]);
    expect(onFiles).toHaveBeenCalledOnce();
    expect(onFiles.mock.calls[0][0].map((f: File) => f.name)).toEqual([
      "scan.PDF", "ledger.xlsx", "photo.jpeg", "register.csv"]);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("passes valid files through and reports the rejected ones", () => {
    const onFiles = vi.fn();
    render(<UploadDropzone onFiles={onFiles} maxMb={1} />);
    drop([file("ok.png"), file("huge.tif", 2 * 1024 * 1024), file("notes.docx")]);
    expect(onFiles.mock.calls[0][0].map((f: File) => f.name)).toEqual(["ok.png"]);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("huge.tif");
    expect(alert).toHaveTextContent("notes.docx");
  });

  it("accepts files from the file picker", () => {
    const onFiles = vi.fn();
    render(<UploadDropzone onFiles={onFiles} />);
    const input = screen.getByLabelText(/choose files/i) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file("x.tiff")] } });
    expect(onFiles).toHaveBeenCalledOnce();
    expect(input.accept).toContain(".xls");
  });
});
