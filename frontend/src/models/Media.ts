export type MediaKind = 'poster' | 'photo' | 'video' | 'ticket' | 'other'

export interface Media {
  id: number
  /** What it is for the user */
  kind: MediaKind
  caption: string
  is_private: boolean
  /** What the file really contains */
  type: 'image' | 'video' | 'audio' | 'pdf' | 'file'
  status: 'uploading' | 'processing' | 'ready'
  /** Copy to show, null when the file cannot be shown */
  url: string | null
  thumb_url: string | null
  width: number | null
  height: number | null
  duration: number | null
  /** The three below are null for visitors, except for PDF and plain files */
  original_url: string | null
  filename: string | null
  size: number | null
}

/** What leaving the page would lose */
export type MediaPending = 'upload' | 'edit' | null

export const MEDIA_KINDS: { value: MediaKind; label: string }[] = [
  { value: 'poster', label: 'Affiche' },
  { value: 'photo', label: 'Photo' },
  { value: 'video', label: 'Vidéo' },
  { value: 'ticket', label: 'Billet' },
  { value: 'other', label: 'Autre' },
]

export const MEDIA_ICONS: Record<Media['type'], string> = {
  image: 'pi-image',
  video: 'pi-video',
  audio: 'pi-volume-up',
  pdf: 'pi-file-pdf',
  file: 'pi-file',
}

export const mediaLabel = (media: Media) =>
  media.caption ||
  (media.kind === 'other' && media.filename) ||
  MEDIA_KINDS.find((k) => k.value === media.kind)?.label ||
  'Fichier'
