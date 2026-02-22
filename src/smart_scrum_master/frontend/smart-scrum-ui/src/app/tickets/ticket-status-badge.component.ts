import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { TicketStatus, LocalTicket } from '../services/local-storage.service';

@Component({
  selector: 'app-ticket-status-badge',
  standalone: true,
  imports: [
    CommonModule,
    MatChipsModule,
    MatIconModule,
    MatTooltipModule
  ],
  template: `
    <mat-chip 
      [class]="'status-badge status-' + status.toLowerCase()"
      [matTooltip]="getTooltip()"
      matTooltipPosition="above">
      <mat-icon class="status-icon">{{ getIcon() }}</mat-icon>
      <span class="status-text">{{ getStatusLabel() }}</span>
    </mat-chip>
  `,
  styles: [`
    .status-badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 4px 12px;
      border-radius: 16px;
      font-size: 12px;
      font-weight: 500;
      cursor: help;
      
      .status-icon {
        font-size: 16px;
        width: 16px;
        height: 16px;
      }
      
      .status-text {
        text-transform: uppercase;
        letter-spacing: 0.5px;
      }
    }
    
    .status-synced {
      background-color: #4caf50;
      color: white;
    }
    
    .status-pending {
      background-color: #ff9800;
      color: white;
    }
    
    .status-modified {
      background-color: #2196f3;
      color: white;
    }
    
    .status-failed {
      background-color: #f44336;
      color: white;
    }
  `]
})
export class TicketStatusBadgeComponent {
  @Input() status!: TicketStatus;
  @Input() ticket?: LocalTicket;
  
  TicketStatus = TicketStatus;

  getIcon(): string {
    switch (this.status) {
      case TicketStatus.SYNCED:
        return 'check_circle';
      case TicketStatus.PENDING:
        return 'cloud_upload';
      case TicketStatus.MODIFIED:
        return 'edit';
      case TicketStatus.FAILED:
        return 'error';
      default:
        return 'help';
    }
  }

  getStatusLabel(): string {
    switch (this.status) {
      case TicketStatus.SYNCED:
        return 'Synced';
      case TicketStatus.PENDING:
        return 'Pending';
      case TicketStatus.MODIFIED:
        return 'Modified';
      case TicketStatus.FAILED:
        return 'Failed';
      default:
        return 'Unknown';
    }
  }

  getTooltip(): string {
    if (!this.ticket) {
      return this.getStatusLabel();
    }

    switch (this.status) {
      case TicketStatus.SYNCED:
        return `Synced to JIRA${this.ticket.jiraId ? ': ' + this.ticket.jiraId : ''}`;
      case TicketStatus.PENDING:
        return 'Pending sync to JIRA - will be synced when online';
      case TicketStatus.MODIFIED:
        return 'Modified locally - needs sync to update JIRA';
      case TicketStatus.FAILED:
        return `Sync failed: ${this.ticket.syncError || 'Unknown error'}. Click sync to retry.`;
      default:
        return 'Unknown status';
    }
  }
}
