import { Routes } from '@angular/router';
import { SearchComponent } from './search/search.component';
import { ChatComponent } from './chat/chat.component';
import { SettingsComponent } from './settings/settings.component';
import { TicketsComponent } from './tickets/tickets.component';
import { MeetingsComponent } from './meetings/meetings.component';
import { MeetingDetailComponent } from './meetings/meeting-detail/meeting-detail.component';

export const routes: Routes = [
  { path: 'search', component: SearchComponent },
  { path: 'chat', component: ChatComponent },
  { path: 'settings', component: SettingsComponent },
  { path: 'tickets', component: TicketsComponent },
  { path: 'meetings', component: MeetingsComponent },
  { path: 'meetings/:id', component: MeetingDetailComponent },
  { path: '', redirectTo: '', pathMatch: 'full' }
];
