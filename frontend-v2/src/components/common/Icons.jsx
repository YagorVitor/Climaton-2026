import { forwardRef } from 'react'
import { WarningIcon as AlertTriangleGlyph } from '@phosphor-icons/react/dist/csr/Warning'
import { ArrowLeftIcon as ArrowLeftGlyph } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { ArrowRightIcon as ArrowRightGlyph } from '@phosphor-icons/react/dist/csr/ArrowRight'
import { ChartBarIcon as BarChart3Glyph } from '@phosphor-icons/react/dist/csr/ChartBar'
import { BookOpenTextIcon as BookOpenGlyph } from '@phosphor-icons/react/dist/csr/BookOpenText'
import { RobotIcon as BotGlyph } from '@phosphor-icons/react/dist/csr/Robot'
import { BuildingsIcon as Building2Glyph } from '@phosphor-icons/react/dist/csr/Buildings'
import { CheckIcon as CheckGlyph } from '@phosphor-icons/react/dist/csr/Check'
import { CheckCircleIcon as CheckCircle2Glyph } from '@phosphor-icons/react/dist/csr/CheckCircle'
import { CaretDownIcon as ChevronDownGlyph } from '@phosphor-icons/react/dist/csr/CaretDown'
import { CaretLeftIcon as ChevronLeftGlyph } from '@phosphor-icons/react/dist/csr/CaretLeft'
import { CaretRightIcon as ChevronRightGlyph } from '@phosphor-icons/react/dist/csr/CaretRight'
import { CircleIcon as CircleGlyph } from '@phosphor-icons/react/dist/csr/Circle'
import { ClipboardTextIcon as ClipboardCheckGlyph } from '@phosphor-icons/react/dist/csr/ClipboardText'
import { ClockIcon as ClockGlyph } from '@phosphor-icons/react/dist/csr/Clock'
import { CrosshairIcon as CrosshairGlyph } from '@phosphor-icons/react/dist/csr/Crosshair'
import { DatabaseIcon as DatabaseGlyph } from '@phosphor-icons/react/dist/csr/Database'
import { ArrowSquareOutIcon as ExternalLinkGlyph } from '@phosphor-icons/react/dist/csr/ArrowSquareOut'
import { EyeIcon as EyeGlyph } from '@phosphor-icons/react/dist/csr/Eye'
import { EyeSlashIcon as EyeOffGlyph } from '@phosphor-icons/react/dist/csr/EyeSlash'
import { FileTextIcon as FileCheck2Glyph } from '@phosphor-icons/react/dist/csr/FileText'
import { FunnelIcon as FilterGlyph } from '@phosphor-icons/react/dist/csr/Funnel'
import { GlobeHemisphereWestIcon as Globe2Glyph } from '@phosphor-icons/react/dist/csr/GlobeHemisphereWest'
import { StackIcon as Layers3Glyph } from '@phosphor-icons/react/dist/csr/Stack'
import { PlantIcon as LeafGlyph } from '@phosphor-icons/react/dist/csr/Plant'
import { CircleNotchIcon as LoaderCircleGlyph } from '@phosphor-icons/react/dist/csr/CircleNotch'
import { GpsFixIcon as LocateFixedGlyph } from '@phosphor-icons/react/dist/csr/GpsFix'
import { SignOutIcon as LogOutGlyph } from '@phosphor-icons/react/dist/csr/SignOut'
import { EnvelopeSimpleIcon as MailGlyph } from '@phosphor-icons/react/dist/csr/EnvelopeSimple'
import { MapTrifoldIcon as MapGlyph } from '@phosphor-icons/react/dist/csr/MapTrifold'
import { MapPinAreaIcon as MapPinGlyph } from '@phosphor-icons/react/dist/csr/MapPinArea'
import { MapPinLineIcon as MapPinnedGlyph } from '@phosphor-icons/react/dist/csr/MapPinLine'
import { ChatsCircleIcon as MessageCircleGlyph } from '@phosphor-icons/react/dist/csr/ChatsCircle'
import { MagnifyingGlassIcon as SearchGlyph } from '@phosphor-icons/react/dist/csr/MagnifyingGlass'
import { PaperPlaneTiltIcon as SendGlyph } from '@phosphor-icons/react/dist/csr/PaperPlaneTilt'
import { ShieldCheckIcon as ShieldCheckGlyph } from '@phosphor-icons/react/dist/csr/ShieldCheck'
import { SlidersHorizontalIcon as SlidersHorizontalGlyph } from '@phosphor-icons/react/dist/csr/SlidersHorizontal'
import { SparkleIcon as SparklesGlyph } from '@phosphor-icons/react/dist/csr/Sparkle'
import { UserCircleIcon as UserRoundGlyph } from '@phosphor-icons/react/dist/csr/UserCircle'
import { UsersThreeIcon as UsersGlyph } from '@phosphor-icons/react/dist/csr/UsersThree'
import { XIcon as XGlyph } from '@phosphor-icons/react/dist/csr/X'
import { XCircleIcon as XCircleGlyph } from '@phosphor-icons/react/dist/csr/XCircle'

// Import only the icons used by the application.
function icon(Glyph, weight = 'duotone') {
  return forwardRef(function EcodadosIcon({ strokeWidth, size = 24, ...props }, ref) {
    return <Glyph ref={ref} size={size} weight={weight} aria-hidden="true" {...props} />
  })
}
export const AlertTriangle = icon(AlertTriangleGlyph)
export const ArrowLeft = icon(ArrowLeftGlyph, 'bold')
export const ArrowRight = icon(ArrowRightGlyph, 'bold')
export const BarChart3 = icon(BarChart3Glyph)
export const BookOpen = icon(BookOpenGlyph)
export const Bot = icon(BotGlyph)
export const Building2 = icon(Building2Glyph)
export const Check = icon(CheckGlyph, 'bold')
export const CheckCircle2 = icon(CheckCircle2Glyph)
export const ChevronDown = icon(ChevronDownGlyph, 'bold')
export const ChevronLeft = icon(ChevronLeftGlyph, 'bold')
export const ChevronRight = icon(ChevronRightGlyph, 'bold')
export const Circle = icon(CircleGlyph)
export const ClipboardCheck = icon(ClipboardCheckGlyph)
export const Clock = icon(ClockGlyph)
export const Crosshair = icon(CrosshairGlyph)
export const Database = icon(DatabaseGlyph)
export const ExternalLink = icon(ExternalLinkGlyph)
export const Eye = icon(EyeGlyph)
export const EyeOff = icon(EyeOffGlyph)
export const FileCheck2 = icon(FileCheck2Glyph)
export const Filter = icon(FilterGlyph)
export const Globe2 = icon(Globe2Glyph)
export const Layers3 = icon(Layers3Glyph)
export const Leaf = icon(LeafGlyph)
export const LoaderCircle = icon(LoaderCircleGlyph, 'bold')
export const LocateFixed = icon(LocateFixedGlyph)
export const LogOut = icon(LogOutGlyph)
export const Mail = icon(MailGlyph)
export const Map = icon(MapGlyph)
export const MapPin = icon(MapPinGlyph)
export const MapPinned = icon(MapPinnedGlyph)
export const MessageCircle = icon(MessageCircleGlyph)
export const Search = icon(SearchGlyph)
export const Send = icon(SendGlyph, 'bold')
export const ShieldCheck = icon(ShieldCheckGlyph)
export const SlidersHorizontal = icon(SlidersHorizontalGlyph)
export const Sparkles = icon(SparklesGlyph)
export const UserRound = icon(UserRoundGlyph)
export const Users = icon(UsersGlyph)
export const X = icon(XGlyph, 'bold')
export const XCircle = icon(XCircleGlyph)
