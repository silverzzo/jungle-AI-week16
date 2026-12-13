export default function Tags({ tags }) {
  return tags.map((tag) => <span key={tag} className="tag">{tag}</span>)
}
