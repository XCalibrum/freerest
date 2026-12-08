/** Dawny formularz całego obiektu. Pola edytuje się teraz każde osobno na ekranie obiektu,
 * a nowy obiekt tworzy okno na wykazie, więc stare adresy prowadzą tam. */

import { Navigate, useParams } from "react-router-dom";

export function ObjectFormPage() {
  const { key } = useParams();
  return <Navigate to={key ? `/obiekty/${key}` : "/obiekty"} replace />;
}
