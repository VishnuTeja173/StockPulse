import { Link } from "react-router-dom"
import { Compass } from "lucide-react"
import { Button, EmptyState } from "../ui"

export default function NotFound() {
  return (
    <EmptyState icon={Compass} title="Page not found"
      body="That page doesn't exist or has moved. Use the menu or search for a stock."
      action={<Link to="/"><Button variant="primary">Back to dashboard</Button></Link>} />
  )
}
