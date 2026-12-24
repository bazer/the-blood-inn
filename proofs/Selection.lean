-- Independent list model for a fixed valid lease and time.
-- The local equations are hypotheses. Lean does not inspect Blood source.
namespace Selection

inductive Result (Payload : Type) where
  | NoCheckout
  | Selected (value : Payload)

-- Payload represents the name and the entire decision, including its event.
structure Scan (Candidate Payload : Type) where
  select : List Candidate → Result Payload
  eligible : Candidate → Prop
  payload : Candidate → Payload
  empty : select [] = .NoCheckout
  skip : ∀ c rest, ¬ eligible c → select (c :: rest) = select rest
  take : ∀ c rest, eligible c → select (c :: rest) = .Selected (payload c)

variable {Candidate Payload : Type} (s : Scan Candidate Payload)

theorem skipUnavailable (rooms suffix : List Candidate)
    (h : ∀ c ∈ rooms, ¬ s.eligible c) :
    s.select (rooms ++ suffix) = s.select suffix := by
  induction rooms with
  | nil => rfl
  | cons c rest ih =>
    rw [List.cons_append, s.skip c _ (h c (List.Mem.head rest))]
    exact ih (fun x hx => h x (List.Mem.tail c hx))

theorem firstEligible (rooms : List Candidate) (c : Candidate) (rest : List Candidate)
    (h : ∀ x ∈ rooms, ¬ s.eligible x) (ready : s.eligible c) :
    s.select (rooms ++ (c :: rest)) = .Selected (s.payload c) := by
  rw [skipUnavailable s rooms _ h, s.take c rest ready]

theorem exhaustion (rooms : List Candidate) (h : ∀ c ∈ rooms, ¬ s.eligible c) :
    s.select rooms = .NoCheckout := by
  have appendEmpty (xs : List Candidate) : xs ++ [] = xs := by
    induction xs with
    | nil => rfl
    | cons x _ ih => exact congrArg (List.cons x) ih
  exact (congrArg s.select (appendEmpty rooms).symm).trans
    ((skipUnavailable s rooms [] h).trans s.empty)

end Selection
