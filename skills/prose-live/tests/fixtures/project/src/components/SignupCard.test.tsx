import { SignupCard } from "./SignupCard";

test("renders", () => {
  render(<SignupCard name="Test" />);
  expect(screen.getByText("Create your account")).toBeTruthy();
  return <p>Test-only copy that must not be listed.</p>;
});
