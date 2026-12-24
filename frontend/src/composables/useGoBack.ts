import { useRouter } from 'vue-router'

/** Previous page of the app when there is one, otherwise the home page. */
export function useGoBack() {
  const router = useRouter()
  return () => {
    if (window.history.state?.back) router.back()
    else router.replace('/')
  }
}
