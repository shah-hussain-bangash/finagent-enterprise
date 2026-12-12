export type NoteSearchItem = { note_id: string; body: string; author_id: string; created_at: string };
export type NoteSearchState = { items?: NoteSearchItem[]; limited?: boolean; error?: string; sessionExpired?: boolean; searchedQuery?: string };
