import type { Concert } from './Concert'
import type { Venue } from './Venue'
import type { Festival } from './Festival'
import type { Attendee } from './Attendee'
import type { Media } from './Media'

export interface Event {
  id: number
  user_id: number | null
  name?: string
  event_date: string
  comments: string
  venue_id: number
  festival_id?: number
  venue?: Venue
  festival?: Festival
  concerts: Concert[]
  attendees?: Attendee[]
  /** Only when a single event is loaded, not in the list */
  media?: Media[]
  /** Small copy of the poster, only in the list */
  poster_url?: string | null
  /** Same, and only for those who can edit it */
  version?: string | null
}

export interface ConcertFormData {
  /** Local identity of the form row; never sent to the API. */
  key: number
  id: number | null
  artist_id: number | null
  comments: string
  setlist: string
  i_played: boolean
}
